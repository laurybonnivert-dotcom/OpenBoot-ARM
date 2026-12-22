"""Contrôles du volume temporaire et du support FAT16 utilisé par le shell Mu."""
import hashlib
import lzma
import re
import tempfile
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import unittest

sys.path.insert(0, 'scripts')
from mu_boot import (COMMANDS, CPU_IDS, END, STACK_SIZE, adt, check_stacks, live_tables,
                     resources, stack_base)
from mu_profile import DSC, DSDT, MEM, UART, checked, profile
from mu_volume import tables, variant

FD = Path(sys.argv.pop(1)).read_bytes()
LAB = Path(sys.argv.pop(1))
MU = Path(sys.argv.pop(1))


class MuLab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(dir='build')
        cls.addClassCleanup(temp.cleanup)
        cls.overlay = Path(temp.name)/'overlay'
        profile(MU, cls.overlay)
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
        lab = adt(True)
        self.assertEqual(re.findall(rb'cpu(\d+)\0', lab), [str(i).encode() for i in CPU_IDS])
        self.assertEqual(lab.count(b'cpm-impl-reg'), 12)
        self.assertNotIn(b'cpu10\0', adt(False))

    def test_pinned_sources(self):
        manifest = Path('audit/mu-profile.sha256').read_text().splitlines()
        self.assertEqual(len(manifest), 5)
        for line in manifest:
            digest, name = line.split()
            self.assertEqual(hashlib.sha256((self.overlay/name).read_bytes()).hexdigest(), digest)

    def test_uart_overlay(self):
        with tempfile.TemporaryDirectory(dir='build') as tmp:
            out = Path(tmp)/'overlay'
            profile(MU, out, uart=True)
            self.assertFalse((self.overlay/UART).exists())
            files = {f.relative_to(out) for f in out.rglob('*') if f.is_file()}
            original = {f.relative_to(self.overlay) for f in self.overlay.rglob('*') if f.is_file()}
            self.assertEqual(files, original | {UART})
            for name in original:
                self.assertEqual((out/name).read_bytes(), (self.overlay/name).read_bytes())
            self.assertEqual(hashlib.sha256((out/UART).read_bytes()).hexdigest(),
                             '0632d02537e9d4fd8a1d826baa0ccb0c4fac3e8bbb31815c7a5332ca4703f1e4')
            with self.assertRaisesRegex(ValueError, 'Source Mu inattendue'):
                checked(out, UART)

    def test_uart_write(self):
        # Exécuter uniquement les deux versions de SerialPortWrite sur des registres factices.
        with tempfile.TemporaryDirectory(dir='build') as tmp:
            out = Path(tmp)/'overlay'
            profile(MU, out, uart=True)
            program = Path('tests/mu_uart.c').read_text()
            for tree, name in [(MU, 'original'), (out, 'patched')]:
                source = (tree/UART).read_text()
                start = source.index('UINTN EFIAPI SerialPortWrite(')
                end = source.index('\n}', start) + 2
                body = source[start:end].replace('SerialPortWrite(', name+'(')
                program = program.replace('/* '+name+' */', body)
            exe = Path(tmp)/'write'
            subprocess.run(['clang', '-std=c11', '-Wall', '-Wextra', '-Werror', '-x', 'c',
                            '-', '-o', exe], input=program, text=True, check=True)
            subprocess.run([exe], check=True, timeout=5)

    def test_modified_input(self):
        with self.assertRaisesRegex(ValueError, 'Source Mu inattendue'):
            checked(self.overlay, MEM)
        with self.assertRaises(FileExistsError):
            profile(MU, self.overlay)

    def test_pcd_and_nodes(self):
        dsc = (self.overlay/DSC).read_text()
        self.assertEqual(re.findall(r'\.PcdCoreCount\|(\d+)', dsc), ['12', '12'])
        self.assertEqual(re.findall(r'\.PcdClusterCount\|(\d+)', dsc), ['3', '3'])
        mem = (self.overlay/MEM).read_text()
        ids = re.search(r'AdtCpuIds\[\] = \{([0-9, ]+)\}', mem)[1]
        self.assertEqual(tuple(map(int, ids.split(','))), CPU_IDS)
        self.assertIn('"/cpus/cpu%d", AdtCpuIds[i]);', mem)

    def test_asl_clusters(self):
        blocks = re.split(r'Device\(CLU\d\)', (self.overlay/DSDT).read_text())[1:]
        self.assertEqual(len(blocks), 3)
        for i, block in enumerate(blocks):
            self.assertIn(f'Name(_UID, 0x{i+1})', block)
            pattern = r'Device\(CPU(.)\)\s*\{\s*Name\(_HID, "ACPI0007"\)\s*Name\(_UID, (\d+)\)'
            self.assertEqual(re.findall(pattern, block),
                             [(f'{uid:X}', str(uid)) for uid in range(4*i, 4*i+4)])

    def test_hob_bounds(self):
        base = END - 4096
        data = (struct.pack('<HH52x', 1, 56) + struct.pack('<HH20xI4xQQ', 3, 48, 5, 0x10000, 0x4000)
                + struct.pack('<HH4x', 65535, 8))
        def read(addr, n):
            return data[addr-base:addr-base+n]
        self.assertEqual(resources(read, base), [(5, 0x10000, 0x4000)])
        for addr in (base+1, base+56, END):
            with self.assertRaises(ValueError):
                resources(read, addr)
        for size in (0, 7, 40, 0xfff8):
            data = data[:58] + struct.pack('<H', size) + data[60:]
            with self.assertRaises(ValueError):
                resources(read, base)

    def test_sparse_reservations(self):
        good = [(5, stack_base(i), STACK_SIZE) for i in CPU_IDS]
        self.assertEqual(check_stacks(good, True), list(CPU_IDS))
        for lost in (11, 12, 13):
            with self.assertRaisesRegex(ValueError, f'cpu{lost} '):
                check_stacks([row for row in good if row[1] != stack_base(lost)], True)

    def test_overlapping_ram(self):
        good = [(5, stack_base(i), STACK_SIZE) for i in CPU_IDS]
        with self.assertRaisesRegex(ValueError, 'cpu13 '):
            check_stacks(good + [(0, stack_base(13)-4096, 8192)], True)
        with self.assertRaisesRegex(ValueError, 'témoin cpu10'):
            check_stacks(good, False)


if __name__ == '__main__':
    unittest.main()
