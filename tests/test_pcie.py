"""Offline selector checks, including independent parsing of the pinned forks."""
import ctypes as c
import json
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile
import unittest

sys.path.insert(0,'scripts')
from pcie_probe import parse

FIELDS = 'phy_reg common_offset phy_offset reset_mask port_reg ltssm_reg port_phy_reg intr2axi_reg'.split()
class Plan(c.Structure):
    _fields_ = [(name,c.c_uint32) for name in FIELDS]

class Pcie(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory(dir='build')
        cls.addClassCleanup(tmp.cleanup)
        root=Path(tmp.name)
        flags=['clang','-Wall','-Wextra','-Werror','port/pcie_layout.c']
        sp.run(flags+['-dynamiclib','-o',root/'layout.dylib'],check=True)
        sp.run(flags+['--target=aarch64-none-elf','-ffreestanding','-c','-o',root/'layout.o'],check=True)
        cls.fn=c.CDLL(str(root/'layout.dylib')).ob_pcie_plan_j614s
        cls.fn.argtypes=[c.c_char_p,c.c_char_p,c.c_uint,c.POINTER(c.c_uint64),
                         c.c_uint,c.c_uint,c.c_uint,c.POINTER(Plan)]
        cls.fn.restype=c.c_int
        cls.data=json.loads(Path('tests/j614s-apcie0.json').read_text())

    def plan(self,port=0,**changes):
        d=dict(self.data,**changes)
        sizes=(c.c_uint64*len(d['sizes']))(*d['sizes'])
        bridges=sum(1<<n for n in d['bridges'])
        out=Plan()
        result=self.fn(d['name'].encode(),d['compatible'].encode(),d['ports'],sizes,
                       len(sizes),bridges,port,c.byref(out))
        if result:
            self.assertEqual(bytes(out),bytes(Plan()))
            return None
        return tuple(getattr(out,k) for k in FIELDS)

    def test_present(self):
        self.assertEqual(self.plan(0),(2,16384,32768,16,7,8,9,11))
        self.assertEqual(self.plan(1),(2,16384,32768,16,14,15,16,18))

    def test_missing(self):
        for port in (2,3,4,0xffffffff):
            self.assertIsNone(self.plan(port))
        self.assertIsNone(self.plan(bridges=[0,4]))
        self.assertEqual(self.plan(3,bridges=[3])[-4:],(28,29,30,32))

    def test_wrong_chip(self):
        for compat in ['apcie,t8103','apcie,t8132','apcie,t6040x','']:
            self.assertIsNone(self.plan(compatible=compat))
        self.assertIsNone(self.plan(name='apcie'))

    def test_bad_layout(self):
        for n in [0,1,3,5,0xffffffff]:
            self.assertIsNone(self.plan(ports=n))
        a=self.data['sizes']
        for sizes in (a[:-1],a+[16384],a[:2]+[0x8000]+a[3:],a[:-1]+[0],a[:-1]+[1]):
            self.assertIsNone(self.plan(sizes=sizes))

    def test_parse(self):
        data='"reg" = <11223344556677880040000000000000>\n"name" = <"apcie0">\n"compatible" = <"apcie,t6040">\n"#ports" = <04000000>'
        self.assertEqual(parse(data),dict(name='apcie0',compatible='apcie,t6040',ports=4,sizes=[16384]))
        with self.assertRaises(ValueError): parse(data.replace('1122',''))

    def test_sources(self):
        for repo,sha in [('NT-for-ASi/m1n1_windows','6dcca4760cd5b1634f3b52f8f741322d6866d991'),
                         ('AsahiLinux/m1n1','1c6e5d8914628250709350418546f6bdc426f8cd')]:
            src=sp.check_output(['git','-C','upstream/'+repo,'show',sha+':src/pcie.c'],text=True)
            self.assertIn('"/arm-io/apcie0"',src)
            branch=src.split('"apcie,t6040"')[1].split('}')[0]
            self.assertIn('&regs_t8132',branch)
            block=src.split('struct reg_info regs_t8132 = {')[1].split('};')[0]
            fields=dict(re.findall(r'\.(\w+)\s*=\s*(\w+)',block))
            self.assertEqual(fields['compat'],'APCIE_T8122')
            self.assertEqual(fields['phy_idx'],fields['phy_common_idx'])
            reset=int(re.search(r'#define\s+'+fields['phy_ctrl_reset']+r'\s+BIT\((\d+)\)',src)[1])
            common=int(re.search(r'phy_common_base \+= (0x\w+)',src)[1],16)
            phy=int(re.search(r'phy_base\[0\] = state->phy_base\[0\] \+ (0x\w+)',src)[1],16)
            self.assertEqual(self.plan(0)[:5],(int(fields['phy_idx']),common,phy,1<<reset,int(fields['shared_reg_count'])))
if __name__=='__main__': unittest.main()
