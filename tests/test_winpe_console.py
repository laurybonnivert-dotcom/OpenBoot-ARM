"""Régressions hors ligne, sans WIM, Unicorn, capture ni disque physique."""
import hashlib
from io import BytesIO
import struct
from pathlib import Path
import signal
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import winpe_console as c


class Display(unittest.TestCase):
    def setUp(self):
        # Motifs synthétiques de deux largeurs, sans aucun pixel de Windows.
        self.frame = bytearray(c.BG * (c.FRAME_BYTES // 4))
        self.prefix = bytes([11]) * c.PREFIX
        self.command = self.prefix + bytes([17]) * (56*4)
        self.draw(c.START, self.command)
        self.y = c.START + 32
        pins = patch.multiple(c, PROMPT=hashlib.sha256(self.prefix*13).hexdigest(),
                              STARTUP=hashlib.sha256(self.command*13).hexdigest())
        pins.start()
        self.addCleanup(pins.stop)

    def draw(self, y, pattern):
        for i in range(y, y+13):
            pos = i*c.STRIDE + c.LEFT
            self.frame[pos:pos+len(pattern)] = pattern

    def test_capture(self):
        # Format du BMP de mu_boot.save_frame. Aucun fichier de Windows.
        size = len(self.frame)
        header = struct.pack('<2sIHHIIiiHH6I', b'BM', 54+size, 0, 0, 54, 40,
                             2560, -1600, 1, 32, 0, size, 0, 0, 0, 0)
        self.assertEqual(c.inspect_bmp(BytesIO(header+self.frame)),
                         ('wpeinit visible sans retour confirmé', None))
        self.draw(self.y, self.prefix)
        self.assertEqual(c.inspect_bmp(BytesIO(header+self.frame)), ('invite vide visible', self.y))
        for bad in (b'XX'+header[2:], header+b'court', header+self.frame+b'!'):
            with self.assertRaises(ValueError):
                c.inspect_bmp(BytesIO(bad))

    def test_scrolled_window(self):
        self.draw(c.START, bytes(len(self.command)))
        self.draw(502, self.command)
        self.draw(518, b'sortie')
        self.draw(550, self.prefix)
        self.assertIsNone(c.prompt_line(self.frame))
        self.assertEqual(c.inspect_frame(self.frame, scrolled=True)[1], 550)
        pos = 559*c.STRIDE + c.LEFT + c.PREFIX
        for i in range(4):
            start = pos + i*c.STRIDE
            self.frame[start:start+32] = bytes.fromhex('cccccc00')*8
        self.assertEqual(c.inspect_frame(self.frame, scrolled=True)[1], 550)
        self.frame[pos+3*c.STRIDE+32] = 255
        self.assertIsNone(c.inspect_frame(self.frame, scrolled=True)[1])
        self.draw(550, self.command)
        self.assertIsNone(c.inspect_frame(self.frame, scrolled=True)[1])

    def test_scrolled_missing_evidence(self):
        self.assertIsNone(c.inspect_frame(self.frame, scrolled=True)[1])
        self.draw(550, self.prefix)
        self.assertIsNone(c.inspect_frame(self.frame, scrolled=True)[1])
        self.draw(502, self.prefix)
        self.draw(518, b'sortie')
        self.assertIsNone(c.inspect_frame(self.frame, scrolled=True)[1])

    def test_startup_only(self):
        self.assertIsNone(c.prompt_line(self.frame))
        with self.assertRaises(ValueError):
            c.prompt_line(b'')

    def test_stale_prompt_and_output(self):
        self.draw(self.y, self.prefix)
        self.draw(self.y+16, b'texte')
        self.assertIsNone(c.prompt_line(self.frame))
        self.draw(self.y+32, self.prefix)
        self.assertEqual(c.prompt_line(self.frame), self.y+32)

    def test_typed_command(self):
        self.draw(self.y, self.command)
        self.assertIsNone(c.prompt_line(self.frame))

    def test_cursor(self):
        self.draw(self.y, self.prefix)
        pos = (self.y+9)*c.STRIDE + c.LEFT + c.PREFIX
        for i in range(4):
            start = pos + i*c.STRIDE
            self.frame[start:start+32] = bytes.fromhex('cccccc00')*8
            if i < 3:
                self.assertIsNone(c.prompt_line(self.frame))
        self.assertEqual(c.prompt_line(self.frame), self.y)
        self.frame[pos+32] = 255
        self.assertIsNone(c.prompt_line(self.frame))

    def test_fragment_after_prompt(self):
        self.draw(self.y, self.prefix)
        pos = (self.y+13)*c.STRIDE + c.LEFT + c.PREFIX
        self.frame[pos:pos+32] = bytes([255])*32
        self.assertIsNone(c.prompt_line(self.frame))

    def test_unrecognized_startup(self):
        self.draw(self.y, self.prefix)
        self.draw(c.START, b'?')
        self.assertIsNone(c.prompt_line(self.frame))


class Sampling(unittest.TestCase):
    def setUp(self):
        self.watch = c.PromptWatch()
        for name in ('CMD.EXE', 'winpeshl.exe', 'Conhost.exe'):
            self.assertTrue(self.watch.process(name))

    def test_requires_all_programs_and_three_seconds(self):
        read = Mock()
        self.assertFalse(self.watch.process(None))
        self.assertIsNone(self.watch.inspect(10, read))
        read.assert_not_called()
        self.watch.process('wpeinit.exe')
        with patch.object(c, 'prompt_line', return_value=134):
            self.assertIsNone(self.watch.inspect(10, read))
            self.assertIsNone(self.watch.inspect(12.99, read))
            self.assertEqual(self.watch.inspect(13, read), 134)
            self.assertEqual(read.call_count, 2)

    def test_movement_loss_and_restart(self):
        self.watch.process('wpeinit.exe')
        with patch.object(c, 'prompt_line', side_effect=[134, 150, None, 150, 150, 150]):
            for now in (1, 4, 7, 10):
                self.assertIsNone(self.watch.inspect(now, Mock()))
            self.watch.process('cmd.exe')
            self.assertIsNone(self.watch.inspect(13, Mock()))
            self.assertEqual(self.watch.inspect(16, Mock()), 150)


class Cancellation(unittest.TestCase):
    def test_marker_and_interrupt(self):
        previous = signal.getsignal(signal.SIGINT)
        with tempfile.TemporaryDirectory() as root:
            for marker in (True, False):
                stopped = threading.Event()
                path = Path(root)/str(marker)
                with self.subTest(marker=marker), self.assertRaises(SystemExit) as exit_code:
                    with c.LabStop(path) as control:
                        control.vm = Mock(emu_stop=stopped.set)
                        if marker:
                            path.touch()
                        else:
                            signal.raise_signal(signal.SIGINT)
                        self.assertTrue(stopped.wait(3))
                self.assertEqual(exit_code.exception.code, 130)
                self.assertTrue(stopped.is_set())
                self.assertFalse(control.worker.is_alive())
                self.assertIs(signal.getsignal(signal.SIGINT), previous)

    def test_no_interference(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root)/'old').touch()
            vm = Mock()
            with self.assertRaisesRegex(ValueError, 'témoin'):
                with c.LabStop(Path(root)/'current') as control:
                    control.vm = vm
                    raise ValueError('témoin')
            vm.emu_stop.assert_not_called()
            self.assertFalse(control.worker.is_alive())


if __name__ == '__main__':
    unittest.main()
