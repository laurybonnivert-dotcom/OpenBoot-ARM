"""Vérifier le terminal ligne par ligne sans clavier, Windows ou Unicorn."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import unittest

from winpe_terminal import LIMIT, LISTINGS, Terminal, allowed, correct


class Session(unittest.TestCase):
    def setUp(self):
        capture = redirect_stdout(io.StringIO())
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)
        source, self.sink = os.pipe()
        self.addCleanup(os.close, source)
        self.addCleanup(self.close_pipe)
        self.term = Terminal(source)

    def close_pipe(self):
        if self.sink is not None:
            os.close(self.sink)
            self.sink = None

    def send(self, data):
        os.write(self.sink, data)

    def receive(self, expected):
        for i, c in enumerate(expected + '\0'):
            self.assertEqual(self.term.exchange(i), ord(c))

    def answer(self, text, ok=True, scroll=0):
        for c in text:
            self.assertEqual(self.term.exchange(0x201 if c == '\n' else 256 + ord(c)), 1)
        self.assertEqual(self.term.exchange(0x300+scroll if scroll else 512), int(ok))

    def test_multiple(self):
        self.send(b'ver\r\ncd\ndir /b cmd.exe\necho openboot 29\n:quit\n')
        for cmd, reply in [('ver', 'Microsoft Windows [Version 10.0.26100.1]'),
                           ('cd', r'X:\Windows\System32'), ('dir /b cmd.exe', 'CMD.EXE'),
                           ('echo openboot 29', 'openboot 29')]:
            self.receive(cmd)
            self.answer(reply)
        self.assertEqual(self.term.exchange(0), 255)
        self.assertEqual(self.term.done, 4)
        self.assertTrue(self.term.verified())

    def test_fragmented(self):
        self.assertEqual(self.term.exchange(0), 0)
        self.send(b'ec')
        self.assertEqual(self.term.exchange(0), 0)
        self.send(b'ho abc\n')
        self.receive('echo abc')
        self.answer('abc')
        self.assertFalse(self.term.verified())
        self.close_pipe()
        self.assertEqual(self.term.exchange(0), 255)
        self.assertTrue(self.term.verified())

    def test_validation(self):
        for cmd in ('', 'echo', 'echo  ', 'echo abc ', 'echo  abc', 'echo x\ny', 'cd ..',
                    'echo é', 'ver&&cd', 'echo on', 'echo off', 'echo x>y', 'echo x|y',
                    'echo ' + 'a'*33):
            self.assertFalse(allowed(cmd), cmd)
        self.assertTrue(allowed('echo ' + 'a'*32))
        self.assertFalse(correct('ver', 'Microsoft Windows [Version 10.0.26101.1]'))

    def test_drain_long_invalid_line(self):
        self.send(b'echo ' + b'x'*300 + b'ver\n\xff\ncd\n')
        for _ in range(4):
            self.assertEqual(self.term.exchange(0), 0)
        self.receive('cd')

    def test_early_eof(self):
        self.send(b'ver')
        self.close_pipe()
        self.assertEqual(self.term.exchange(0), 255)
        self.assertFalse(self.term.verified())

    def test_mismatch_and_replay(self):
        self.send(b'echo first\necho second\n')
        self.receive('echo first')
        self.answer('second', False)
        self.assertEqual(self.term.exchange(0), 255)
        self.assertFalse(self.term.verified())

    def test_no_interleaving(self):
        self.send(b'cd\nver\n')
        self.assertEqual(self.term.exchange(0), ord('c'))
        self.assertEqual(self.term.exchange(0), 255)
        self.assertEqual(self.term.exchange(2), 255)
        self.assertFalse(self.term.verified())

    def test_listings_and_scroll(self):
        self.send(b'dir /b win*.exe\ndir /b wp*.exe\necho suite\n:quit\n')
        self.receive('dir /b win*.exe')
        self.answer('winpeshl.exe\nwininit.exe\nWINLOGON.EXE', scroll=2)
        self.receive('dir /b wp*.exe')
        self.answer('wpeutil.exe\nwpeinit.exe\nwpr.exe', scroll=5)
        self.receive('echo suite')
        self.answer('suite', scroll=3)
        self.assertEqual(self.term.exchange(0), 255)
        self.assertEqual((self.term.rows, self.term.scrolled, self.term.done), (7, 10, 3))
        self.assertTrue(self.term.verified())

    def test_listing_exact(self):
        names = LISTINGS['dir /b w*.exe']
        self.assertEqual(len(names), 13)
        self.assertTrue(correct('dir /b w*.exe', '\n'.join(reversed(names))))
        for rows in (names[1:], names+[names[0]], names[1:]+[names[1]], names+['extra']):
            self.assertFalse(correct('dir /b w*.exe', '\n'.join(rows)))
        for cmd in ('dir /b *', 'dir /b *.exe', 'dir /b w*.exe /s', 'dir /b w*.exe>log'):
            self.assertFalse(allowed(cmd))

    def test_truncated_listing(self):
        self.send(b'dir /b wp*.exe\nver\n')
        self.receive('dir /b wp*.exe')
        self.answer('wpeinit.exe\nwpr.exe', False, scroll=2)
        self.assertEqual(self.term.done, 0)
        self.assertEqual(self.term.scrolled, 0)
        self.assertFalse(self.term.verified())

    def test_invalid_framing(self):
        self.send(b'cd\n')
        self.receive('cd')
        self.assertEqual(self.term.exchange(0x201), 0)
        self.assertEqual(self.term.exchange(0x315), 255)
        self.assertEqual(self.term.exchange(0x300), 255)
        self.assertFalse(self.term.verified())

    def test_scroll_sequence(self):
        data = Path(__file__).with_name('winpe_scroll.txt').read_bytes()
        commands = data.decode('ascii').splitlines()
        self.assertEqual(len(commands), LIMIT)
        self.send(data)
        for cmd in commands:
            self.assertTrue(allowed(cmd))
            self.receive(cmd)
            if cmd in LISTINGS:
                answer = '\n'.join(LISTINGS[cmd])
            elif cmd.startswith('echo '):
                answer = cmd[5:]
            else:
                answer = {'ver': 'Microsoft Windows [Version 10.0.26100.1]',
                          'cd': r'X:\Windows\System32', 'dir /b cmd.exe': 'cmd.exe'}[cmd]
            self.answer(answer)
        self.assertTrue(self.term.verified())
        self.assertEqual(self.term.rows, 48)

    def test_count_bound(self):
        self.assertEqual(LIMIT, 16)
        self.send(b'echo abc\n'*(LIMIT+1))
        for _ in range(LIMIT):
            self.receive('echo abc')
            self.answer('abc')
        self.assertTrue(self.term.verified())
        self.assertEqual(self.term.exchange(0), 255)


if __name__ == '__main__':
    unittest.main()
