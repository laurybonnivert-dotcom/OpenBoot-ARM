"""Contrôles du volume temporaire et du support FAT16 utilisé par le shell Mu."""
import lzma
from pathlib import Path
import runpy
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
from mu_boot import COMMANDS, adt, live_tables
from mu_volume import tables, variant

FD = Path(sys.argv.pop(1)).read_bytes()
LAB = Path(sys.argv.pop(1))


class MuLab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.target = tables(LAB, True)
        cls.image = variant(FD, cls.target)

    def test_unknown_fd(self):
        with self.assertRaisesRegex(ValueError, 'FD Mu inconnu'):
            variant(FD[:-1], self.target.copy())

    def test_volume(self):
        self.assertEqual(len(FD), len(self.image))
        self.assertEqual(FD[:0x16000], self.image[:0x16000])
        h = self.image[0x16000:0x16018]
        self.assertEqual((sum(h[:23])-h[17]) % 256, 0)
        end = 0x16000 + int.from_bytes(h[20:23], 'little')
        fv = lzma.decompress(self.image[0x16030:end], format=lzma.FORMAT_ALONE)[8:]
        self.assertEqual(len(fv), struct.unpack_from('<Q', fv, 32)[0])
        self.assertEqual(sum(struct.unpack_from('<36H', fv)) % 65536, 0)
        pos = 72
        while fv[pos:pos+24].strip(b'\xff'):
            h = fv[pos:pos+24]
            self.assertEqual((sum(h[:23])-h[17]) % 256, 0)
            n = int.from_bytes(h[20:23], 'little')
            self.assertGreaterEqual(n, 24)
            self.assertLessEqual(pos+n, len(fv))
            pos += (n+7) & ~7
        self.assertFalse(fv[pos:].strip(b'\xff'))

    def test_uids(self):
        dsdt = self.target[b'DSDT']
        self.assertEqual(sum(dsdt) % 256, 0)
        self.assertEqual(dsdt.count(b'ACPI0007'), 12)
        for i in range(12):
            uid = bytes([i]) if i < 2 else bytes([10, i])
            self.assertIn(b'CPU%X\x08_HID\rACPI0007\0\x08_UID' % i + uid, dsdt)
        self.assertEqual(self.target[b'APIC'].count(struct.pack('<Q', 0xf10000000)), 1)

    def test_medium(self):
        media = runpy.run_path('scripts/qemu-acpi.py')['media']
        data = media(b'A'*513, COMMANDS)
        self.assertEqual(data[512:65*512], data[65*512:129*512])
        self.assertEqual(struct.unpack_from('<3H', data, 512+8), (5, 65535, 65535))
        self.assertEqual(data[165*512:165*512+len(COMMANDS)], COMMANDS)
        self.assertEqual(data[129*512+32:129*512+43], b'STARTUP NSH')
        self.assertEqual(data[162*512+64:162*512+75], b'OBPROBE EFI')
        for bad in (b'', bytes(513)):
            with self.assertRaises(ValueError):
                media(b'x', bad)

    def test_root_rejected(self):
        with self.assertRaisesRegex(ValueError, 'RSDP'):
            live_tables(lambda addr, size: bytes(size), 0, self.target, True)

    def test_adt(self):
        self.assertIn(b'cpu11\0', adt(True))
        self.assertNotIn(b'cpu8\0', adt(False))


if __name__ == '__main__':
    unittest.main()
