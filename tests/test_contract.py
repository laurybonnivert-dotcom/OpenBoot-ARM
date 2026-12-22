import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from contract import read,check

class Guest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=read()
    def test_j313(self):
        self.assertEqual(check(*self.data)['regions'],6)
    def test_invalid_layouts(self):
        g,*rest=self.data
        for changes,reason in [({'cpu_count':12},'CPU count'),({'virtual_fb_stride':1024},'stride'),
                               ({'ramdisk_base':g['adt_base']},'overlap'),({'firmware_base':'0x1'},'firmware')]:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError,reason):
                check(dict(g,**changes),*rest)
    def test_gicr(self):
        g,d,m,v=self.data
        with self.assertRaisesRegex(ValueError,'GICR base'):
            check(g,d,m,v.replace('0xF10000000','0xF20000000'))
    def test_duplicate(self):
        g,d,m,v=self.data
        with self.assertRaisesRegex(ValueError,'MPIDR'):
            check(g,d,m.replace('GET_MPIDR(0, 0, 0, 1)','GET_MPIDR(0, 0, 0, 0)'),v)

if __name__=='__main__':
    unittest.main()
