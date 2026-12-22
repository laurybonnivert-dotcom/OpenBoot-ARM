"""Reprise de lecture et refus EL2 dans une petite VM sans périphériques."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
import mu_retry as retry
from mu_boot import ADT, ARGS, RAM, arm, uni
from mu_console import PC, PS
from mu_remap import NEW_ARGS, TLBI
from mu_handoff import ENTER, HOST, RESULT, STOP, call, load_host, relocate
from mu_stage2 import ADT_PAGE, PAGE, POOL, Stage2

REF = Path(sys.argv.pop(1))
LDR, STR, MARKER = 0xb9400009, 0xb9000009, 0x81423105
X0, X4, X9 = arm.UC_ARM64_REG_X0, arm.UC_ARM64_REG_X4, arm.UC_ARM64_REG_X9
DONE, REPEATED, BAD_ACCESS, BAD_ADDRESS, BAD_PC, PRESENT, MAP_FAILED, BAD_SOURCE = range(2, 10)


class GuestCase(unittest.TestCase):
    remap = False

    @classmethod
    def setUpClass(cls):
        cls.image = load_host(REF)
        cls.code = retry.compile_handler(remap=cls.remap)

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

    def leaf_slot(self, ipa):
        table = POOL
        for shift in (36, 25):
            slot = table + 8*((ipa >> shift) & 0x7ff)
            desc, = struct.unpack('<Q', self.vm.mem_read(slot, 8))
            self.assertEqual(desc & 3, 3)
            table = desc & ((1 << 50)-PAGE)
        return table + 8*((ipa >> 14) & 0x7ff)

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


class MemoryAbort(GuestCase):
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
        slot = self.leaf_slot(ADT)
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


class LiveMapping(GuestCase):
    remap = True
    old = 0x1122334455667788
    new = 0xaabbccddeeff1234

    def setUp(self):
        super().setUp()
        vm = self.vm
        for base, value in ((ARGS, self.old), (NEW_ARGS, self.new)):
            vm.mem_map(base, PAGE)
            vm.mem_write(base+40, struct.pack('<Q', value))
        self.remove(ADT)
        # Lire la même adresse en EL1 avant et après la faute ADT. Écrire
        # ensuite la valeur relue à l’adresse voisine, dans la même exécution.
        # ldr x11,[x1,#40] / ldr w9,[x0] / ldr x12,[x1,#40] / str x12,[x1,#48]
        self.start = retry.FAULT_PC-4
        self.stop = self.start+16
        vm.mem_write(self.start, struct.pack('<5I', 0xf940142b, LDR, 0xf940142c, 0xf900182c, 0xd503201f))

    def launch(self, reject=None):
        vm = self.vm
        vm.reg_write(X0, ADT)
        vm.reg_write(arm.UC_ARM64_REG_X1, ARGS)
        vm.reg_write(X4, self.start)
        if not reject:
            slot = self.leaf_slot(ARGS)
            self.assertEqual(vm.mem_read(slot, 8), struct.pack('<Q', ARGS | 0x7ff))
            neighbours = [bytes(vm.mem_read(slot+off, 8)) for off in (-8, 8)]
        self.stage.enable()
        if reject:
            self.refused(HOST+ENTER, self.stop, reject)
            self.assertIsNone(self.stage.leaf(ADT))
            return
        vm.emu_start(HOST+ENTER, self.stop, count=3000)
        self.assertEqual(vm.reg_read(PC), self.stop)
        self.assertEqual(vm.reg_read(PS) & 0x1f, 5)
        self.assertEqual(retry.status(vm), DONE)
        self.assertEqual(vm.reg_read(X9), MARKER)
        self.assertEqual(vm.reg_read(arm.UC_ARM64_REG_X11), self.old)
        # Même descripteur final avec ou sans TLBI. Seul l’accès CPU les distingue.
        self.assertEqual(vm.mem_read(slot, 8), struct.pack('<Q', NEW_ARGS | 0x7ff))
        self.assertEqual([vm.mem_read(slot+off, 8) for off in (-8, 8)], neighbours)
        return vm.reg_read(arm.UC_ARM64_REG_X12)

    def test_hot_read_write(self):
        self.stage.map(ARGS, ARGS, PAGE)
        before = bytes(self.vm.mem_read(ARGS, PAGE))
        self.assertEqual(self.launch(), self.new)
        self.assertEqual(self.vm.mem_read(ARGS, PAGE), before)
        self.assertEqual(self.vm.mem_read(NEW_ARGS+40, 16), struct.pack('<QQ', self.new, self.new))

    def test_break_before_make(self):
        self.stage.map(ARGS, ARGS, PAGE)
        slot = self.leaf_slot(ARGS)
        observed = []

        def observe(cpu, pc, size, data):
            observed.append(bytes(cpu.mem_read(slot, 8)))

        self.vm.hook_add(uni.UC_HOOK_CODE, observe, begin=TLBI, end=TLBI)
        self.assertEqual(self.launch(), self.new)
        self.assertEqual(observed, [bytes(8)])

    def test_control_no_tlbi(self):
        # Témoin négatif sur cette version d’Unicorn uniquement. Aucune
        # garantie architecturale de garder une entrée sans invalidation.
        self.stage.map(ARGS, ARGS, PAGE)
        self.assertEqual(self.vm.mem_read(TLBI, 4), struct.pack('<I', 0xd50c83df))
        self.vm.mem_write(TLBI, struct.pack('<I', 0xd503201f))
        self.assertEqual(self.launch(), self.old)
        self.assertEqual(self.vm.mem_read(ARGS+48, 8), struct.pack('<Q', self.old))
        self.assertEqual(self.vm.mem_read(NEW_ARGS+48, 8), bytes(8))

    def test_block_instead_of_page(self):
        # La lecture initiale est valide, mais le bloc L2 ne doit pas être scindé à chaud.
        before = self.stage.leaf(ARGS)
        self.launch(reject=BAD_SOURCE)
        self.assertEqual(self.stage.leaf(ARGS), before)

    def test_read_only_source(self):
        self.stage.map(ARGS, ARGS, PAGE)
        slot = self.leaf_slot(ARGS)
        readonly = struct.pack('<Q', ARGS | (0x7ff & ~(1 << 7)))
        self.vm.mem_write(slot, readonly)
        self.launch(reject=BAD_SOURCE)
        self.assertEqual(self.vm.mem_read(slot, 8), readonly)

    def test_wrong_source(self):
        self.stage.map(ARGS, NEW_ARGS, PAGE)
        self.launch(reject=BAD_SOURCE)
        self.assertEqual(self.stage.leaf(ARGS), (NEW_ARGS | 0x7ff, 14))

    def test_exposed_destination(self):
        self.stage.map(ARGS, ARGS, PAGE)
        self.stage.map(NEW_ARGS, NEW_ARGS, PAGE)
        self.launch(reject=BAD_SOURCE)
        self.assertEqual(self.stage.leaf(ARGS), (ARGS | 0x7ff, 14))


if __name__ == '__main__':
    unittest.main()
