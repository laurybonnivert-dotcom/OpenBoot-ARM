"""Contrôles AArch64 sur des pages de RAM factices, sans périphérique hôte."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
from mu_boot import arm, uni
from mu_console import PC, PS
from mu_handoff import call, load_host, relocate
from mu_stage2 import BACKING, BLOCK, HCR, LOW, MAP, PAGE, POOL, Stage2, TRANSLATE, VTCR

REF = Path(sys.argv.pop(1))
CODE = 0x50000000
UNMAP = 0x1cd0c
# ldr x1, [x0] puis str x1, [x0, #8]
TRANSFER = struct.pack('<II', 0xf9400001, 0xf9000401)
X0, X1 = arm.UC_ARM64_REG_X0, arm.UC_ARM64_REG_X1


class Translation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load_host(REF)

    def setUp(self):
        vm = self.vm = uni.Uc(uni.UC_ARCH_ARM64, uni.UC_MODE_ARM)
        vm.ctl_set_cpu_model(arm.UC_CPU_ARM64_A57)
        vm.cpr_write(3, 6, 1, 1, 0, 0x401)
        vm.reg_write(arm.UC_ARM64_REG_CPACR_EL1, 3 << 20)
        relocate(vm, self.image)
        self.s = Stage2(vm)
        # La page voisine existe aussi dans la RAM physique. Seule la
        # traduction doit empêcher le processeur invité de la toucher.
        for addr in (LOW, BACKING, CODE):
            vm.mem_map(addr, 2*PAGE)
        vm.mem_write(CODE, TRANSFER)
        vm.mem_write(LOW, b'identity')
        vm.mem_write(BACKING, b'remapped')
        self.s.map(CODE, CODE, PAGE)
        self.s.map(LOW, BACKING, PAGE)

    def execute(self, target, pc=CODE, enabled=True):
        vm = self.vm
        vm.reg_write(X0, target)
        vm.reg_write(X1, 0x1234)
        vm.reg_write(PS, 0x3c5)
        if enabled:
            self.s.enable()
        else:
            vm.cpr_write(*HCR, 1 << 31)
            vm.ctl_flush_tb()
        faults = []

        def fault(cpu, number, user):
            faults.append((number, cpu.reg_read(PC)))
            cpu.emu_stop()

        vm.hook_add(uni.UC_HOOK_INTR, fault)
        vm.emu_start(pc, pc+8, count=2)
        return faults

    def test_remapped(self):
        self.assertEqual(self.execute(LOW), [])
        self.assertEqual(self.vm.reg_read(PC), CODE+8)
        self.assertEqual(self.vm.mem_read(BACKING, 16), b'remapped'*2)
        self.assertEqual(self.vm.mem_read(LOW, 16), b'identity'+bytes(8))

    def test_control_without_vm(self):
        self.assertEqual(self.execute(LOW, enabled=False), [])
        self.assertEqual(self.vm.mem_read(LOW, 16), b'identity'*2)
        self.assertEqual(self.vm.mem_read(BACKING, 16), b'remapped'+bytes(8))

    def test_unmapped_load(self):
        self.assertEqual(self.execute(LOW+PAGE), [(4, CODE)])
        self.assertEqual(self.vm.reg_read(X1), 0x1234)

    def test_unmapped_store(self):
        # La lecture des huit derniers octets réussit, le stockage suivant échoue.
        self.vm.mem_write(BACKING+PAGE-8, b'boundary')
        self.assertEqual(self.execute(LOW+PAGE-8), [(4, CODE+4)])
        self.assertEqual(self.vm.reg_read(X1), int.from_bytes(b'boundary', 'little'))
        for base in (LOW, BACKING):
            self.assertEqual(self.vm.mem_read(base+PAGE, 8), bytes(8))

    def test_unmapped_instruction(self):
        self.vm.mem_write(CODE+PAGE, TRANSFER)
        self.assertEqual(self.execute(LOW, CODE+PAGE), [(3, CODE+PAGE)])

    def test_remove_before_entry(self):
        self.assertEqual(call(self.vm, UNMAP, LOW, PAGE), 0)
        self.assertIsNone(self.s.leaf(LOW))
        self.assertEqual(self.execute(LOW), [(4, CODE)])

    def test_block_split(self):
        start = 0x60000000
        self.s.map(start, start, BLOCK)
        self.assertEqual(self.s.leaf(start), (start | 0x7fd, 25))
        self.s.map(start+PAGE, BACKING, PAGE)
        for offset, pa in [(0, start), (PAGE, BACKING), (2*PAGE, start+2*PAGE)]:
            self.assertEqual(self.s.leaf(start+offset), (pa | 0x7ff, 14))
            self.assertEqual(call(self.vm, TRANSLATE, start+offset+3), pa+3)

    def test_bounds(self):
        for addr in [LOW-1, LOW+PAGE, 1 << 44]:
            self.assertIsNone(self.s.leaf(addr))
        for offset in (0, 1, 2, 3, 0xfff, PAGE-1):
            self.assertEqual(call(self.vm, TRANSLATE, LOW+offset), BACKING+offset)

    def test_invalid_mapping(self):
        before = self.s.snapshot()
        for bad in [(LOW+1, BACKING, PAGE), (LOW, BACKING+8, PAGE), (LOW, BACKING, 0),
                    (LOW, BACKING, 4096), ((1 << 44)-PAGE, BACKING, PAGE*2)]:
            with self.assertRaisesRegex(ValueError, 'plage'):
                self.s.map(*bad)
        self.assertEqual(call(self.vm, MAP, LOW+4, BACKING, PAGE) & 0xffffffff, 0xffffffff)
        self.assertEqual(self.s.snapshot(), before)

    def test_snapshot(self):
        self.assertEqual(self.s.snapshot(), [(CODE, CODE | 0x7fc, PAGE, 1, 1),
                                             (LOW, BACKING | 0x7fc, PAGE, 1, 1)])
        self.assertEqual(call(self.vm, TRANSLATE, LOW), BACKING)
        self.assertEqual(self.vm.cpr_read(3, 4, 2, 1, 0), POOL)

    def test_invalid_vtcr(self):
        self.vm.cpr_write(*VTCR, 0)
        with self.assertRaisesRegex(ValueError, 'VTCR_EL2'):
            self.s.enable()


if __name__ == '__main__':
    unittest.main()
