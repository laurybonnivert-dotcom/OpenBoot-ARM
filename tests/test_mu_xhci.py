"""Anneaux et interruption xHCI sans firmware, disque ni moteur ARM64."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import mu_xhci as x

LOW = 0x9f0010000
CMD, TABLE, EV = LOW, LOW+256, LOW+512


class Rings(unittest.TestCase):
    def setUp(self):
        self.ram = bytearray(1024)
        self.edges = []
        self.dev = x.Controller(self, LOW, LOW+len(self.ram), self.edges.append)
        self.mem_write(TABLE, struct.pack('<QII', EV, 16, 0))
        self.pair(x.CRCR, CMD | 1)
        self.pair(x.ERSTBA, TABLE)
        self.pair(x.ERDP, EV)
        self.write(x.ERSTSZ, 1)

    def mem_read(self, addr, size):
        self.assertTrue(LOW <= addr <= LOW+len(self.ram)-size)
        return self.ram[addr-LOW:addr-LOW+size]

    def mem_write(self, addr, data):
        self.assertTrue(LOW <= addr <= LOW+len(self.ram)-len(data))
        self.ram[addr-LOW:addr-LOW+len(data)] = data

    def write(self, off, value):
        self.dev.write(None, off, 4, value, None)

    def pair(self, off, value):
        self.write(off, value & 0xffffffff)
        self.write(off+4, value >> 32)

    def read(self, off):
        return self.dev.read(None, off, 4, None)

    def submit(self, n=1, control=x.NOOP | 1):
        self.mem_write(CMD, struct.pack('<QII', 0, 0, control)*n)
        self.write(x.DOORBELL, 0)

    def test_irq_after_unmask(self):
        self.write(x.CMD, x.RUN)
        self.submit()
        self.assertEqual(self.mem_read(EV, 16), struct.pack('<QII', CMD, 1 << 24, 33 << 10 | 1))
        self.assertEqual(self.read(x.IMAN), x.IP)
        self.write(x.IMAN, x.IE)
        self.assertEqual(self.edges, [])
        self.write(x.CMD, x.RUN | x.INTE)
        self.write(x.DOORBELL, 0)
        self.assertEqual(self.edges, [True])
        self.assertEqual(self.dev.used, 1)
        self.write(x.STS, 8)
        self.assertEqual(self.edges, [True])
        self.write(x.IMAN, x.IE | x.IP)
        self.pair(x.ERDP, (EV+16) | x.EHB)
        self.assertEqual(self.edges, [True, False])
        self.assertEqual(self.dev.used, 0)

    def test_second_event_reasserts_after_ehb(self):
        self.write(x.CMD, 5)
        self.write(x.IMAN, 2)
        self.submit(2)
        self.write(x.IMAN, 3)
        self.assertEqual(self.edges, [True, False])
        self.pair(x.ERDP, EV+16)
        self.assertEqual(self.edges, [True, False])
        self.pair(x.ERDP, (EV+16) | x.EHB)
        self.assertEqual(self.edges, [True, False, True])
        self.assertEqual(self.dev.used, 1)
        self.write(x.IMAN, 3)
        self.pair(x.ERDP, (EV+32) | x.EHB)
        self.assertEqual(self.edges, [True, False, True, False])

    def test_reset(self):
        self.write(x.CMD, 5)
        self.write(x.IMAN, 2)
        self.submit()
        with self.assertRaises(ValueError):
            self.write(x.CMD, x.RESET)
        self.write(x.CMD, 0)
        self.write(x.CMD, x.RESET)
        self.assertEqual(self.edges, [True, False])
        self.assertEqual([self.read(i) for i in (x.STS, x.ERSTBA, x.IMAN, x.ERDP)], [1, 0, 0, 0])

    def test_bad_segment(self):
        for addr, count in [(TABLE, 16), (CMD, 16), (LOW+832, 16), (EV+1, 16),
                            (LOW-64, 16), (EV, 15), (EV, 4097)]:
            self.mem_write(TABLE, struct.pack('<QII', addr, count, 0))
            self.pair(x.ERDP, addr)
            with self.assertRaises(ValueError):
                self.write(x.CMD, 5)
            self.assertEqual(self.read(x.STS), 1)
        self.assertFalse(self.edges)

    def test_bad_table_and_command(self):
        for off, value in [(x.CRCR, CMD), (x.CRCR, CMD+3), (x.CRCR, LOW+961),
                           (x.ERSTBA, LOW-64), (x.ERSTBA, TABLE+1)]:
            self.pair(off, value)
            with self.assertRaises(ValueError):
                self.write(x.CMD, 5)
            self.pair(off, CMD+1 if off == x.CRCR else TABLE)

    def test_cycle_and_unknown_command(self):
        self.write(x.CMD, 5)
        self.submit(control=x.NOOP)
        self.assertEqual(self.dev.used, 0)
        with self.assertRaises(ValueError):
            self.submit(control=1)
        self.assertEqual(self.mem_read(EV, 16), bytes(16))

    def test_full_and_wrap(self):
        self.write(x.CMD, 5)
        with self.assertRaises(ValueError):
            self.submit(16)
        self.assertEqual(self.dev.used, 15)
        self.assertEqual(self.mem_read(EV+240, 16), bytes(16))
        self.pair(x.ERDP, (EV+240) | x.EHB)
        self.write(x.DOORBELL, 0)
        self.assertEqual((self.dev.used, self.dev.producer, self.dev.cycle), (1, 0, 0))
        self.pair(x.ERDP, EV | x.EHB)
        self.assertEqual(self.dev.used, 0)

    def test_reject_skip(self):
        self.write(x.CMD, 5)
        self.submit()
        for addr in [EV+32, EV+4, EV+256, EV-16]:
            with self.assertRaises(ValueError):
                self.pair(x.ERDP, addr)
        self.assertEqual(self.dev.used, 1)

    def test_mmio_strict(self):
        for off, size in [(0, 1), (2, 4), (0x3000, 4)]:
            with self.assertRaises(ValueError):
                self.dev.read(None, off, size, None)
            with self.assertRaises(ValueError):
                self.dev.write(None, off, size, 0, None)
        with self.assertRaises(ValueError):
            self.write(x.DOORBELL, 0)


if __name__ == '__main__':
    unittest.main()
