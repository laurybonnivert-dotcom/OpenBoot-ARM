import ctypes as c
import json
from pathlib import Path
import unittest

root = Path(__file__).resolve().parents[1]
u = c.c_uint32

class Host(c.Structure):
    _fields_ = [(k,u) for k in ('chip','board','p','e','clusters','count')] + [
        ('ram',c.c_uint64),('units',u*12)]

match = c.CDLL(str(root/'build/profile.dylib')).ob_matches_lab_host
match.argtypes = [c.POINTER(Host)]
match.restype = c.c_int

class Profile(unittest.TestCase):
    def setUp(self):
        d = json.loads((root/'tests/j614s.json').read_text())
        units = [int(x,16) for x in d['units']]
        self.h = Host(int(d['chip'],16),d['board_id'],d['p'],d['e'],d['clusters'],
                      len(units),d['ram'],(u*12)(*units))

    def test_reference(self):
        self.assertEqual(match(self.h),1)
    def test_order(self):
        self.h.units[:] = self.h.units[::-1]
        self.assertEqual(match(self.h),1)
    def test_wrong_profile(self):
        for k,v in dict(chip=0x8103,board=5,p=10,e=2,clusters=2,count=8,ram=8<<30).items():
            with self.subTest(field=k):
                h = Host.from_buffer_copy(self.h)
                setattr(h,k,v)
                self.assertEqual(match(h),0)
    def test_null(self):
        self.assertEqual(match(None),0)
    def test_bad_units(self):
        for v in [0,4,0x300,0xffffffff]:
            self.h.units[11]=v
            self.assertEqual(match(self.h),0)

if __name__ == '__main__':
    unittest.main()
