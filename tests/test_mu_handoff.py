"""Contrats binaires et contrôles négatifs du transfert assisté m1n1 → Mu."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import unittest

sys.path.insert(0, 'scripts')
import mu_handoff as h
from mu_boot import ARGS, BASE, RAM, arm, platform_vm
from mu_console import PC, PS

REF, MU, FD = (Path(sys.argv.pop(1)) for _ in range(3))


class Handoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = h.load_host(REF)
        cls.fd = FD.read_bytes()

    def setUp(self):
        self.vm = platform_vm(bytes(4096), True)
        h.relocate(self.vm, self.image)

    def test_abi(self):
        # Vérifier les deux déclarations C sur la cible sans lier de code tiers.
        for path, digest in [
            (REF/'m1n1_windows/src/xnuboot.h', 'f713f0319caa7eac67734c6b52644fc6d13566ee'),
            (MU/'Silicon/Apple/AppleSiliconPkg/Include/Library/AppleDTLib.h',
             '0808012463916b8265658cebe150b15431853ba2'),
        ]:
            raw = path.read_bytes()
            self.assertEqual(hashlib.sha1(b'blob %d\0' % len(raw)+raw).hexdigest(), digest)
            text = raw.decode()
            start = text.index('#define CMDLINE_LENGTH_RV1')
            end = text.index('\n};', text.index('struct boot_args {'))+3
            source = '''#include <stddef.h>
typedef unsigned short u16, UINT16;
typedef unsigned int u32, UINT32;
typedef unsigned long long u64, UINT64;
typedef void VOID;
''' + text[start:end] + '''
_Static_assert(sizeof(struct boot_args) == 0x480, "taille");
#define CHECK(member, pos) _Static_assert(offsetof(struct boot_args, member) == pos, #member)
CHECK(virt_base, 8);
CHECK(phys_base, 16);
CHECK(mem_size, 24);
CHECK(top_of_kernel_data, 32);
CHECK(video, 40);
CHECK(machine_type, 88);
CHECK(devtree, 96);
CHECK(devtree_size, 104);
CHECK(rv3.mem_size_actual, 0x478);
'''
            subprocess.run(['clang', '--target=aarch64-none-elf', '-ffreestanding', '-std=c11',
                            '-Werror', '-fsyntax-only', '-x', 'c', '-'], input=source, text=True, check=True)

    def test_layout(self):
        self.assertEqual(h.layout(self.vm, h.SIZES), h.EXPECTED)

    def test_overflow_and_null(self):
        self.assertEqual(h.call(self.vm, h.COMPUTE, 2**64-4096, 0x2000, 0, 0, 0, 0, h.RESULT), 0)
        self.assertEqual(h.call(self.vm, h.COMPUTE, RAM, *h.SIZES, 0), 0)
        with self.assertRaisesRegex(ValueError, 'débordement'):
            h.layout(self.vm, (2**64-1, *h.SIZES[1:]))

    def test_incompatible_layout(self):
        for i in range(len(h.SIZES)):
            sizes = list(h.SIZES)
            sizes[i] += 0x4000
            with self.assertRaisesRegex(ValueError, 'plan incompatible'):
                h.layout(self.vm, sizes)

    def test_unknown_fd(self):
        with self.assertRaisesRegex(ValueError, 'FD UART inconnu'):
            h.prepare(self.vm, self.fd[:-1])

    def test_quarantine(self):
        h.prepare(self.vm, self.fd)
        self.vm.mem_write(h.HOST+h.QUARANTINE, struct.pack('<I', 1))
        self.vm.emu_start(h.HOST+h.CALL, h.HOST+h.PARK, count=32)
        self.assertEqual(self.vm.reg_read(PC), h.HOST+h.PARK)
        self.assertEqual(self.vm.reg_read(PS) & 15, 9)
        self.assertEqual(self.vm.mem_read(h.HOST+h.SAVED_SP, 8), bytes(8))

    def test_entry(self):
        h.prepare(self.vm, self.fd)
        self.vm.emu_start(h.HOST+h.CALL, BASE, count=64)
        self.assertEqual(self.vm.reg_read(PC), BASE)
        h.check_entry(self.vm)
        self.vm.mem_write(ARGS+96, struct.pack('<Q', h.ADT))
        with self.assertRaisesRegex(ValueError, 'virtuelle ADT'):
            h.check_entry(self.vm)

    def test_wrong_x0(self):
        h.prepare(self.vm, self.fd)
        self.vm.mem_write(h.REGS, struct.pack('<Q', BASE))
        self.vm.emu_start(h.HOST+h.CALL, BASE, count=64)
        self.assertEqual(self.vm.reg_read(arm.UC_ARM64_REG_X0), BASE)
        with self.assertRaisesRegex(ValueError, 'X0-X4'):
            h.check_entry(self.vm)


if __name__ == '__main__':
    unittest.main()
