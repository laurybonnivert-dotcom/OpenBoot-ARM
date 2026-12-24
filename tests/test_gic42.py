"""Comparer le profil de recompilation Mu à la MADT de référence du T6040."""
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, 'scripts')
from mu_profile import DSC, MADT, MMIO, profile
from mu_volume import GIC36, GIC42, GICC42, checksum, tables

TREE, ACPI = Path(sys.argv.pop(1)), Path(sys.argv.pop(1))


class Layout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(dir='build')
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.overlay = cls.root/'overlay'
        profile(TREE, cls.overlay, high=True, uart=True)
        cls.madt = tables(ACPI, True, high=True)[b'APIC']
        cls.pcd = dict(re.findall(r'\.Pcd(Gic\w+Base)\|(0x[0-9a-f]+)',
                                  (cls.overlay/DSC).read_text()))

    def test_map(self):
        names = ('GicDistributorBase', 'GicRedistributorsBase', 'GicInterruptInterfaceBase')
        self.assertEqual(tuple(int(self.pcd[n], 16) for n in names), (*GIC42[:2], GICC42))
        for i, base in enumerate(GIC42, 5):
            self.assertIn(f'APPLE_CORE_SYSTEM_MMIO_RANGE_{i}_BASE 0x{base:X}',
                          (self.overlay/MMIO).read_text())

    def test_compiled_madt(self):
        header = self.root/'values.h'
        values = (ACPI/'values.h').read_text()
        for key in ('GicDistributorBase', 'GicRedistributorsBase'):
            values, n = re.subn(rf'(?m)^#define _PCD_VALUE_Pcd{key} .+$',
                                f'#define _PCD_VALUE_Pcd{key} {self.pcd[key]}ULL', values)
            self.assertEqual(n, 1)
        header.write_text(values)
        inc = TREE/'MU_BASECORE/MdePkg/Include'
        obj, raw = self.root/'madt.o', self.root/'madt.raw'
        subprocess.run(['clang', '-target', 'aarch64-none-elf', '-ffreestanding', '-fshort-wchar',
                        '-fno-common', '-I', inc, '-I', inc/'AArch64',
                        '-I', TREE/'Common/TIANO/EmbeddedPkg/Include',
                        '-I', TREE/'Silicon/Apple/AppleSiliconPkg/Include',
                        '-include', 'Uefi.h', '-include', header, '-x', 'c', '-c',
                        self.overlay/MADT, '-o', obj], check=True)
        subprocess.run(['cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin/llvm-objcopy',
                        '--dump-section', f'.data={raw}', obj], check=True)
        self.assertEqual(checksum(raw.read_bytes()), self.madt)

    def test_profiles(self):
        for table, expected in [(self.madt, GIC42), (tables(ACPI, True)[b'APIC'], GIC36)]:
            self.assertEqual(sum(table) % 256, 0)
            bases = tuple(struct.unpack_from('<Q', table, 44+12*80+n)[0] for n in (8, 28, 48))
            self.assertEqual(bases, expected)
        self.assertEqual(self.madt, (ACPI/'madt.aml').read_bytes())

    def test_no_j313(self):
        with self.assertRaisesRegex(ValueError, 'réservé'):
            tables(ACPI, False, high=True)


if __name__ == '__main__':
    unittest.main()
