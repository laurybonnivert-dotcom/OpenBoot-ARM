"""Régressions du clavier USB sur des images synthétiques, sans QEMU ni WIM."""
from hashlib import sha256
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import winpe_hid as h


class Screen(unittest.TestCase):
    def setUp(self):
        self.frame = bytearray(h.HEADER + h.BG*(800*600))
        self.lines = []
        for n in range(3):
            if n == 1:
                self.lines.append(None)
                continue
            pattern = bytes([50+n])*24
            self.lines.append((1, sha256(pattern*13).hexdigest()))
            for i in range(13):
                self.draw(16*n+i, 0, pattern)

    def draw(self, y, x, data):
        pos = len(h.HEADER)+3*((h.TOP+y)*800+h.LEFT+x)
        self.frame[pos:pos+len(data)] = data

    def test_cursor(self):
        self.assertTrue(h.matches(self.frame, self.lines))
        for i in range(9, 13):
            self.draw(32+i, 8, b'\xcc'*24)
            self.assertEqual(h.matches(self.frame, self.lines), i == 12)

    def test_wrong_output_or_stale_prompt(self):
        for y, x in [(0, 0), (16, 0), (32, 0), (32, 17), (48, 0), (460, 766)]:
            original = self.frame.copy()
            self.draw(y, x, b'\xff')
            self.assertFalse(h.matches(self.frame, self.lines))
            self.frame = original

    def test_bad_geometry(self):
        self.assertFalse(h.matches(self.frame[:-1], self.lines))
        self.assertFalse(h.matches(self.frame.replace(b'800 600', b'600 800'), self.lines))
        self.assertFalse(h.matches(self.frame, self.lines*10))


def device(cmd, **args):
    if cmd == 'qom-get':
        return {'keys': 'usb-kbd', 'xhci': 'qemu-xhci'}[args['path'].split('/')[-1]]


class Keyboard(unittest.TestCase):
    def setUp(self):
        self.qmp = Mock(deadline=time.monotonic()+60)
        self.qmp.call.side_effect = device

    def events(self):
        return [(e['data']['key']['data'], e['data']['down'])
                for call in self.qmp.call.call_args_list for e in call.kwargs.get('events', [])]

    @patch.object(h.time, 'sleep')
    @patch.object(h, 'wait_screen')
    def test_key_pairs(self, wait, sleep):
        h.session(self.qmp, None)
        sequence = [*'vev', 'backspace', 'r', 'ret', *'cd', 'ret',
                    *'echo', 'spc', *'test', 'spc', *'6040', 'ret']
        self.assertEqual(self.events(), [(key, down) for key in sequence for down in (True, False)])
        self.assertEqual(wait.call_count, 8)

    @patch.object(h.time, 'sleep')
    @patch.object(h, 'wait_screen')
    def test_stop_before_enter_or_next_command(self, wait, sleep):
        for step, count in [(0, 0), (1, 3), (2, 5), (3, 6)]:
            self.qmp.reset_mock()
            wait.side_effect = [None]*step+[TimeoutError()]
            with self.assertRaises(TimeoutError):
                h.session(self.qmp, None)
            self.assertEqual(len(self.events()), count*2)

    @patch.object(h, 'wait_screen')
    def test_no_keyboard(self, wait):
        self.qmp.call.side_effect = ['qemu-xhci', 'usb-mouse']
        with self.assertRaises(ValueError):
            h.session(self.qmp, None)
        self.assertFalse(self.events())

    @patch.object(h.select, 'select', return_value=([0], [], []))
    @patch.object(h.os, 'read')
    def test_interactive(self, read, ready):
        for value, expected in [(b'cd\r\n', 'cd'), (b':quit\n', None), (b'', None)]:
            read.side_effect = [bytes([v]) for v in value]+[b'']
            self.assertEqual(h.read_command(self.qmp.deadline), expected)
        for value in (b'cd', b'cd & ver\n', b'x'*33, b'\xff\n'):
            read.side_effect = [bytes([v]) for v in value]+[b'']
            with self.assertRaises(ValueError):
                h.read_command(self.qmp.deadline)
        ready.return_value = ([], [], [])
        with self.assertRaises(TimeoutError):
            h.read_command(self.qmp.deadline)

    def test_isolation(self):
        args = h.command(Path('build/test'))
        for flag, value in [('-nic', 'none'), ('-display', 'none'), ('-accel', 'tcg'),
                            ('-smp', '1'), ('-qmp', 'stdio')]:
            self.assertEqual(args[args.index(flag)+1], value)
        drives = [args[i+1] for i, a in enumerate(args) if a == '-drive']
        self.assertEqual(len(drives), 3)
        for disk in drives:
            self.assertIn('file=build/test/', disk)
            if not disk.endswith('vars.fd'):
                self.assertIn('readonly=on', disk)


if __name__ == '__main__':
    unittest.main()
