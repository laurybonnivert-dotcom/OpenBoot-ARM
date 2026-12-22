"""Cross-check laboratory ACPI with the pinned m1n1 redistributor decoder."""
import ctypes as c
import json
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile
import unittest

sys.path.insert(0, 'scripts')
from topology import FIXTURE, validate

folder = Path(sys.argv.pop(1))
acpi = runpy.run_path('scripts/check-acpi.py')
pin = '57541fa9930776f68beefdf5470b7ac2a25faf73'

class Addr(c.Structure):
    _fields_ = [('cpu', c.c_uint32), ('reg', c.c_uint64)]

class Lab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(dir='build')
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name in ['hv_vgic_redist.h', 'hv_vgic_redist.c']:
            (root/name).write_bytes(sp.check_output(['git','-C','upstream/paulsmir/m1n1_windows',
                                                     'show',pin+':src/'+name]))
        flags = ['clang','-Wall','-Werror','-DHV_VGIC_REDIST_HOST_TEST']
        sp.run(flags+['-dynamiclib','port/topology.c',root/'hv_vgic_redist.c',
                      '-o',root/'test.dylib'],check=True)
        sp.run(['clang','-Wall','-Werror','--target=aarch64-none-elf','-ffreestanding',
                '-c','port/topology.c','-o',root/'topology.o'],check=True)
        cls.lib = c.CDLL(str(root/'test.dylib'))
        for fn in (cls.lib.ob_vcpu,cls.lib.ob_host_cpu):
            fn.argtypes = [c.c_uint]
            fn.restype = c.c_int
        cls.lib.ob_guest_affinity.argtypes = [c.c_uint,c.POINTER(c.c_uint64)]
        cls.lib.hv_vgic_redist_decode.argtypes = [c.c_uint64,c.c_uint64,c.c_uint32,c.POINTER(Addr)]
        cls.lib.hv_vgic_redist_decode.restype = c.c_bool
        cls.raw = [(folder/(n+'.raw')).read_bytes() for n in ('madt','pptt','gtdt')]
        cls.rows = [b for _,b in acpi['entries'](cls.raw[0],44)]
        cls.cpus = json.loads(FIXTURE.read_text())

    def test_round_trip(self):
        validate(self.cpus)
        for cpu in self.cpus:
            self.assertEqual(self.lib.ob_host_cpu(cpu['logical']), cpu['cpu_id'])
            self.assertEqual(self.lib.ob_vcpu(cpu['cpu_id']), cpu['logical'])

    def test_invalid_ids(self):
        for i in [8,9,14,0xffffffff]:
            self.assertEqual(self.lib.ob_vcpu(i), -1)
        self.assertEqual(self.lib.ob_host_cpu(12), -1)
        self.assertEqual(self.lib.ob_guest_affinity(0,None), -1)
        self.assertEqual(self.lib.ob_guest_affinity(12,c.byref(c.c_uint64())), -1)

    def test_wrong_host(self):
        rows = [dict(x) for x in self.cpus]
        rows[8]['cpu_id']=8
        with self.assertRaises(ValueError): validate(rows)

    def test_tables(self):
        self.assertEqual(acpi['verify'](*self.raw,profile='t6040-lab')['cpus'],12)
        with self.assertRaises(ValueError): acpi['verify'](*self.raw)

    def test_affinities(self):
        for i in range(12):
            value=c.c_uint64()
            self.assertEqual(self.lib.ob_guest_affinity(i,c.byref(value)),0)
            self.assertEqual(value.value, acpi['u'](self.rows[i],68,8))

    def test_asahi_cpu_nodes(self):
        # AsahiLinux/linux 8488d50b, t6040-j614s.dts -> t6040.dtsi -> t6041.dtsi.
        # Full set of CPU reg values, including four absent from our macOS capture.
        nodes = {
            'E': (0, 1, 2, 3),
            'P': (0x10100, 0x10101, 0x10102, 0x10103, 0x10104, 0x10105,
                  0x10200, 0x10201, 0x10202, 0x10203, 0x10204, 0x10205),
        }
        remaining = set(nodes['E'] + nodes['P'])
        for cpu in self.cpus:
            matches = [reg for reg in nodes[cpu['kind']] if (reg & 0xffff) == cpu['reg']]
            self.assertEqual(len(matches), 1)
            reg = matches[0]
            self.assertEqual(reg, acpi['u'](self.rows[cpu['logical']], 68, 8))
            remaining.remove(reg)
        self.assertEqual(remaining, {0x10104, 0x10105, 0x10204, 0x10205})

    def test_decoder(self):
        r=self.rows[13]
        base,size=acpi['u'](r,4,8),acpi['u'](r,12)
        self.assertEqual((base,size),(0x5100000000,0x180000))
        decode=self.lib.hv_vgic_redist_decode
        out=Addr()
        for i in range(12):
            for reg in (0,0x10000,0x1ffff):
                self.assertTrue(decode(base+i*0x20000+reg,base,12,c.byref(out)))
                self.assertEqual((out.cpu,out.reg),(i,reg))
        for addr in [base-1,base+size,0xf10000000]:
            self.assertFalse(decode(addr,base,12,c.byref(out)))

    def test_corrupt_mpidr(self):
        m=bytearray(self.raw[0])
        m[44+11*80+68]^=1
        with self.assertRaisesRegex(ValueError,'MPIDR'):
            acpi['verify'](m,*self.raw[1:],profile='t6040-lab')

if __name__=='__main__': unittest.main()
