"""Reprise de lecture et refus EL2 dans une petite VM sans périphériques."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
import mu_retry as retry
from mu_boot import ADT, RAM, arm, uni
from mu_console import PC, PS
from mu_handoff import ENTER, HOST, RESULT, STOP, call, load_host, relocate
from mu_stage2 import ADT_PAGE, PAGE, POOL, Stage2

REF = Path(sys.argv.pop(1))
LDR, STR, MARKER = 0xb9400009, 0xb9000009, 0x81423105
X0, X4, X9 = arm.UC_ARM64_REG_X0, arm.UC_ARM64_REG_X4, arm.UC_ARM64_REG_X9
DONE, REPEATED, BAD_ACCESS, BAD_ADDRESS, BAD_PC, PRESENT = range(2, 8)


class MemoryAbort(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load_host(REF)
        cls.code = retry.compile_handler()

    def setUp(self):
        vm = self.vm = uni.Uc(uni.UC_ARCH_ARM64, uni.UC_MODE_ARM)
        vm.ctl_set_cpu_model(arm.UC_CPU_ARM64_A57)
        vm.cpr_write(3, 6, 1, 1, 0, 0x401)
        relocate(vm, self.image)
        self.stage = Stage2(vm)
        vm.mem_map(retry.FAULT_PC & -PAGE, PAGE)
        vm.mem_map(ADT_PAGE, PAGE)
        vm.mem_write(ADT_PAGE, struct.pack('<I', MARKER))
        self.stage.map(RAM, RAM, 0x4000000)
        self.stage.map(ADT, ADT_PAGE, PAGE)
        retry.install(vm, self.code)

    def remove(self, target):
        self.assertEqual(call(self.vm, retry.WINDOW, target, 0), 1)
        self.assertIsNone(self.stage.leaf(target))

    def refused(self, start, stop, reason):
        with self.assertRaises(uni.UcError) as err:
            self.vm.emu_start(start, stop, count=3000)
        self.assertEqual(err.exception.errno, uni.UC_ERR_EXCEPTION)
        self.assertEqual(self.vm.reg_read(PS) & 0x1f, 9)
        self.assertEqual(retry.status(self.vm), reason)
        self.assertEqual(self.vm.mem_read(ADT_PAGE, 4), struct.pack('<I', MARKER))

    def guest(self, reason=DONE, target=ADT, instruction=LDR, pc=retry.FAULT_PC):
        vm = self.vm
        self.remove(target)
        vm.mem_write(pc, struct.pack('<II', instruction, 0xd503201f))
        vm.reg_write(X0, target)
        vm.reg_write(X4, pc)
        vm.reg_write(X9, 0xabc)
        self.stage.enable()
        if reason == DONE:
            vm.emu_start(HOST+ENTER, pc+4, count=3000)
            self.assertEqual(vm.reg_read(PC), pc+4)
            self.assertEqual(vm.reg_read(PS) & 0x1f, 5)
            self.assertEqual(vm.reg_read(X9), MARKER)
            self.assertEqual(retry.status(vm), DONE)
        else:
            self.refused(HOST+ENTER, pc+4, reason)
            self.assertIsNone(self.stage.leaf(target))

    def test_return_and_load(self):
        self.guest()

    def test_store(self):
        self.guest(BAD_ACCESS, instruction=STR)

    def test_other_page(self):
        self.guest(BAD_ADDRESS, target=ADT+PAGE)
        self.assertEqual(self.stage.leaf(ADT), (ADT_PAGE | 0x7ff, 14))

    def test_other_pc(self):
        self.guest(BAD_PC, pc=retry.FAULT_PC+4)

    def test_already_recovered(self):
        self.vm.mem_write(retry.STATUS, struct.pack('<Q', DONE))
        self.guest(REPEATED)

    def test_second_fault(self):
        vm = self.vm
        self.remove(ADT)
        self.remove(ADT+PAGE)
        # Après le LDR W9 rejoué, LDR W10,[X1] touche la page suivante.
        vm.mem_write(retry.FAULT_PC, struct.pack('<III', LDR, 0xb940002a, 0xd503201f))
        vm.reg_write(X0, ADT)
        vm.reg_write(arm.UC_ARM64_REG_X1, ADT+PAGE)
        vm.reg_write(X4, retry.FAULT_PC)
        # Le gestionnaire C utilise X9. Lire la sauvegarde invitée avant son entrée.
        entries = []

        def observe(cpu, pc, size, data):
            saved_x9, = struct.unpack('<Q', cpu.mem_read(cpu.reg_read(X0)+9*8, 8))
            entries.append((retry.status(cpu), saved_x9))

        vm.reg_write(X9, 0xabc)
        vm.hook_add(uni.UC_HOOK_CODE, observe, begin=retry.HANDLER, end=retry.HANDLER)
        self.stage.enable()
        self.refused(HOST+ENTER, retry.FAULT_PC+8, REPEATED)
        self.assertEqual(vm.cpr_read(3, 4, 4, 0, 1), retry.FAULT_PC+4)
        self.assertEqual(vm.cpr_read(3, 4, 6, 0, 0), ADT+PAGE)
        self.assertEqual(entries, [(0, 0xabc), (DONE, MARKER)])
        self.assertEqual(self.stage.leaf(ADT), (ADT_PAGE | 0x7ff, 14))
        self.assertIsNone(self.stage.leaf(ADT+PAGE))

    def test_no_read_permission(self):
        vm = self.vm
        # Descendre dans les tables de m1n1 puis retirer les deux bits S2AP.
        table = POOL
        for shift in (36, 25):
            slot = table + 8*((ADT >> shift) & 0x7ff)
            desc, = struct.unpack('<Q', vm.mem_read(slot, 8))
            self.assertEqual(desc & 3, 3)
            table = desc & ((1 << 50)-PAGE)
        slot = table + 8*((ADT >> 14) & 0x7ff)
        self.assertEqual(vm.mem_read(slot, 8), struct.pack('<Q', ADT_PAGE | 0x7ff))
        denied = struct.pack('<Q', ADT_PAGE | (0x7ff & ~(3 << 6)))
        vm.mem_write(slot, denied)
        vm.mem_write(retry.FAULT_PC, struct.pack('<II', LDR, 0xd503201f))
        vm.reg_write(X0, ADT)
        vm.reg_write(X4, retry.FAULT_PC)
        self.stage.enable()
        self.refused(HOST+ENTER, retry.FAULT_PC+4, BAD_ACCESS)
        self.assertEqual(vm.cpr_read(3, 4, 5, 2, 0), 0x9389000f)
        self.assertEqual(vm.mem_read(slot, 8), denied)

    def handler(self, reason, esr=0x93890007, hpfar=ADT >> 8, opcode=LDR, mode=5):
        # Entrée directe en EL2 pour isoler des contextes incohérents.
        vm = self.vm
        if reason != PRESENT:
            self.remove(ADT)
        before = self.stage.leaf(ADT)
        vm.mem_write(retry.FAULT_PC, struct.pack('<I', opcode))
        vm.mem_write(RESULT, struct.pack('<Q', ADT))
        vm.reg_write(X0, RESULT)
        vm.cpr_write(3, 4, 5, 2, 0, esr)
        vm.cpr_write(3, 4, 6, 0, 0, ADT)
        vm.cpr_write(3, 4, 6, 0, 4, hpfar)
        vm.cpr_write(3, 4, 4, 0, 0, mode)
        vm.cpr_write(3, 4, 4, 0, 1, retry.FAULT_PC)
        self.refused(retry.HANDLER, STOP, reason)
        self.assertEqual(self.stage.leaf(ADT), before)

    def test_present(self):
        self.handler(PRESENT)

    def test_table_walk(self):
        self.handler(BAD_ACCESS, esr=0x93890087)

    def test_hpfar(self):
        self.handler(BAD_ADDRESS, hpfar=(ADT+PAGE) >> 8)

    def test_opcode(self):
        self.handler(BAD_PC, opcode=STR)

    def test_el0(self):
        self.handler(BAD_ACCESS, mode=0)


if __name__ == '__main__':
    unittest.main()
