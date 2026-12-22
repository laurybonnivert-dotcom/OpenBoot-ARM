"""MADT pairs for the J614sAP guest model and an independent VM layout."""
import ctypes as c
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile
import unittest

folder = Path(sys.argv.pop(1))
U64 = c.c_uint64
INVALID = (1 << 64) - 1


class Mapping(c.Structure):
    _fields_ = [('vm', U64 * 12), ('model', U64 * 12), ('ready', c.c_uint32)]


def fix(buf):
    struct.pack_into('<I', buf, 4, len(buf))
    buf[9] = 0
    buf[9] = -sum(buf) & 255
    return bytes(buf)


def change(table, index, offset, fmt, value):
    data = bytearray(table)
    struct.pack_into('<' + fmt, data, 44 + 80*index + offset, value)
    return fix(data)


class Affinity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(dir='build')
        cls.addClassCleanup(temp.cleanup)
        lib = Path(temp.name) / 'affinity.dylib'
        sp.run(['clang', '-dynamiclib', '-Wall', '-Wextra', '-Werror', 'port/affinity.c',
                'port/topology.c', '-o', lib], check=True)
        cls.api = c.CDLL(str(lib))
        cls.api.ob_affinity_init.argtypes = [c.POINTER(Mapping), c.c_char_p, c.c_size_t,
                                              c.c_char_p, c.c_size_t]
        cls.api.ob_translate.argtypes = [c.POINTER(Mapping), c.c_int, U64,
                                         c.c_uint32, c.POINTER(U64)]
        cls.model = (folder/'madt.aml').read_bytes()
        cls.vm = cls.model
        for uid in range(12):
            cls.vm = change(cls.vm, uid, 68, 'Q', uid)

    def setUp(self):
        self.map = Mapping()
        self.assertEqual(self.init(self.vm, self.model), 0)

    def init(self, vm, model):
        return self.api.ob_affinity_init(c.byref(self.map), vm, len(vm), model, len(model))

    def convert(self, source, value, online=0xfff):
        dest = U64()
        uid = self.api.ob_translate(c.byref(self.map), source, value, online, c.byref(dest))
        return uid, dest.value

    def test_roundtrip(self):
        for uid in range(12):
            expected = struct.unpack_from('<Q', self.model, 44 + uid*80 + 68)[0]
            self.assertEqual(self.convert(0, uid), (uid, expected))
            self.assertEqual(self.convert(1, expected), (uid, uid))

    def test_reordered(self):
        data = bytearray(self.vm)
        data[44:1004] = b''.join(self.vm[i:i+80] for i in reversed(range(44, 1004, 80)))
        # Also permute the VM MPIDRs and exercise Aff3 without changing either UID.
        vm = change(fix(data), 0, 68, 'Q', 1 << 32)
        model = fix(bytearray(b'OEM0' + self.model[4:]))
        self.assertEqual(self.init(vm, model), 0)
        self.assertEqual(self.convert(0, 1 << 32), (11, 0x10203))
        self.assertEqual(self.convert(1, 0x10203), (11, 1 << 32))
        self.assertEqual(self.convert(0, 11), (-1, INVALID))

    def test_duplicates(self):
        for offset, fmt in ((8, 'I'), (68, 'Q')):
            for value in (0, 1 << 31):
                self.assertEqual(self.init(change(self.vm, 1, offset, fmt, value), self.model), -1)

    def test_offline(self):
        for uid in range(12):
            self.assertEqual(self.convert(0, uid, 0xfff ^ (1 << uid)), (-1, INVALID))
        self.assertEqual(self.init(change(self.vm, 2, 12, 'I', 0), self.model), -1)

    def test_bad_table(self):
        for bad in (self.vm[:43], self.vm[:-1], fix(bytearray(self.vm[:44+11*80])),
                    change(self.vm, 0, 1, 'B', 0), b'PPTT' + self.vm[4:],
                    self.vm[:-1] + bytes([self.vm[-1] ^ 1])):
            self.assertEqual(self.init(bad, self.model), -1)

    def test_failed_reload(self):
        self.assertEqual(self.convert(0, 0), (0, 0))
        self.assertEqual(self.init(self.vm, change(self.model, 8, 68, 'Q', 99)), -1)
        self.assertEqual(self.convert(0, 0), (-1, INVALID))

    def test_invalid_lookup(self):
        for args in ((0, 12), (1, 8), (2, 0), (0, 0, 0x1fff), (0, 1 << 31)):
            self.assertEqual(self.convert(*args), (-1, INVALID))


if __name__ == '__main__':
    unittest.main()
