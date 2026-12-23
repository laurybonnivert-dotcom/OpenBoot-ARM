"""Régressions de la route de laboratoire dans l'image complète de m1n1."""
from pathlib import Path
import signal
import struct
import sys
import unittest

from aic_controller import AIC, Controller, DRAIN, GATES, GLOBAL, HW, SPI, STARTED, UPDATE, call


class Relay(unittest.TestCase):
    def setUp(self):
        signal.alarm(10)
        self.addCleanup(signal.alarm, 0)
        self.ctrl = Controller(self.ref)

    def test_binding(self):
        c = self.ctrl
        self.assertFalse(c.bind(spi=64))
        self.assertFalse(c.bind(affinity=0x10203))
        self.assertFalse(c.bind(affinity=1 << 31))
        c.vm.mem_write(AIC+8, struct.pack('<I', 2))
        self.assertFalse(c.bind())
        c.vm.mem_write(AIC+8, struct.pack('<I', 3))
        self.assertTrue(c.bind())
        self.assertFalse(c.bind())

    def test_alias(self):
        c = self.ctrl
        self.assertTrue(c.bind())
        for reason in ((1 << 16) | SPI, (4 << 16) | HW, (1 << 24) | (1 << 16) | HW):
            c.event(reason)
            self.assertFalse(any(c.lrs) or c.vi or c.masks or c.ipis)
        c.event()
        self.assertEqual(c.iar(), SPI)

    def test_priority(self):
        c = self.ctrl
        self.assertTrue(c.bind())
        c.pmr = 0x60
        c.event()
        self.assertFalse(c.vi)
        self.assertEqual(c.iar(), 1023)
        self.assertEqual(c.masks, [True])
        c.pmr = 0x61
        call(c.vm, UPDATE)
        self.assertTrue(c.vi)
        self.assertEqual(c.iar(), SPI)
        self.assertFalse(c.vi)
        c.eoi(SPI)
        self.assertEqual(c.masks, [True, False])

    def test_full(self):
        c = self.ctrl
        self.assertTrue(c.bind())
        # Huit IRQ de priorité inférieure déjà actives. L'EOIR libère LR3.
        busy = [(2 << 62) | (1 << 60) | (0x90 << 48) | (100+i) for i in range(8)]
        c.lrs[:] = busy
        c.event()
        self.assertEqual(c.lrs, busy)
        self.assertFalse(c.vi)
        c.eoi(103)
        self.assertTrue(c.vi)
        self.assertEqual(c.lrs[3] & 0xffffffff, SPI)
        self.assertEqual(c.lrs[:3]+c.lrs[4:], busy[:3]+busy[4:])
        self.assertEqual(c.iar(), SPI)
        c.eoi(SPI)
        self.assertEqual(c.masks, [True, False])

    def test_eoi_order(self):
        c = self.ctrl
        self.assertTrue(c.bind())
        c.event()
        c.eoi(SPI)
        self.assertEqual(c.masks, [True])
        self.assertTrue(c.vi)
        self.assertEqual(c.iar(), SPI)
        c.eoi(SPI+1)
        self.assertEqual(c.masks, [True])
        c.eoi(SPI)
        c.eoi(SPI)
        self.assertEqual(c.masks, [True, False])
        self.assertFalse(any(c.lrs))

    def test_duplicate(self):
        c = self.ctrl
        self.assertTrue(c.bind())
        c.event()
        c.event()
        self.assertEqual(c.iar(), SPI)
        c.event()
        self.assertEqual(c.iar(), 1023)
        c.eoi(SPI)
        self.assertFalse(any(c.lrs))
        self.assertEqual(c.masks, [True, True, True, False])
        c.event()
        self.assertEqual(c.iar(), SPI)
        c.eoi(SPI)
        self.assertEqual(c.masks[-2:], [True, False])

    def remote(self):
        c = self.ctrl
        c.vm.mem_write(STARTED+13, b'\1')
        c.vm.mem_write(GATES+4*13, struct.pack('<I', 11))
        self.assertTrue(c.bind(0x10203))
        c.event()
        self.assertEqual(c.ipis, [13])
        self.assertFalse(c.vi or any(c.lrs))
        c.select(13)
        return c

    def test_delayed_ipi(self):
        c = self.remote()
        call(c.vm, DRAIN)
        self.assertTrue(c.vi)
        self.assertEqual(c.iar(), SPI)
        c.select(0)
        c.eoi(SPI)
        self.assertEqual(c.masks, [True])
        c.select(13)
        c.eoi(SPI)
        self.assertEqual(c.masks, [True, False])

    def test_retired(self):
        c = self.remote()
        c.vm.mem_write(STARTED+13, b'\0')
        call(c.vm, DRAIN)
        self.assertFalse(c.vi or any(c.lrs))
        self.assertEqual(c.masks, [True])

    def test_quarantine(self):
        c = self.ctrl
        self.assertTrue(c.bind())
        c.event()
        self.assertEqual(c.iar(), SPI)
        c.vm.mem_write(GLOBAL, struct.pack('<I', 1))
        c.eoi(SPI)
        self.assertFalse(c.vi or any(c.lrs))
        self.assertEqual(c.masks, [True])


if __name__ == '__main__':
    Relay.ref = Path(sys.argv.pop(1))
    unittest.main()
