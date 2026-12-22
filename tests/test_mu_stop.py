"""Refus EL2 du profil compilé, avec et sans le vrai PrePi de Mu."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
from mu_boot import ADT, ARGS, RAM, arm, platform_vm, uni
from mu_console import PC, PS
from mu_handoff import CALL, ENTER, HOST, PARK, call, load_host, prepare, relocate
from mu_remap import NEW_ARGS, TLBI
from mu_retry import DISPATCH, FAULT_PC, RETURN, WINDOW
from mu_stage2 import ADT_PAGE, PAGE, POOL
from mu_stop import ACTIVE, OBSERVED, RETRY, STOP_REGS, Linked
from mu_sync import ABORT, BHL, EXIT, IN_GUEST, PMCR, PROXY, UNLOCKED, check_lock, u64

REF, FD = (Path(sys.argv.pop(1)) for _ in range(2))
UNLOCK, QUARANTINE, WFE = HOST+0x5f944, HOST+0x1b688, HOST+0x1b680
WDT, RENDEZVOUS = HOST+0xba8c29, HOST+0x109908
LDR, STR, MARKER = 0xb9400009, 0xb9000009, 0x81423105
DONE, REPEATED, BAD_ACCESS, BAD_ADDRESS, BAD_PC, PRESENT, MAP_FAILED, BAD_SOURCE = range(2, 10)


class Terminal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load_host(REF, Linked.profile)

    def slot(self, ipa):
        table = POOL
        for shift in (36, 25):
            desc = u64(self.vm, table+8*((ipa >> shift) & 0x7ff))
            self.assertEqual(desc & 3, 3)
            table = desc & ((1 << 50)-PAGE)
        return table+8*((ipa >> 14) & 0x7ff)

    def setup_guest(self, *, arm_lab=True, target=ADT, instruction=LDR, pc=FAULT_PC,
                    repeated=False, wrong_args=False):
        vm = self.vm = uni.Uc(uni.UC_ARCH_ARM64, uni.UC_MODE_ARM)
        vm.ctl_set_cpu_model(Linked.cpu_model)
        vm.cpr_write(3, 6, 1, 1, 0, 0x401)
        relocate(vm, self.image, Linked.profile)
        stage = self.stage = Linked(vm)
        for page in (pc & -PAGE, ADT_PAGE, ARGS, NEW_ARGS):
            vm.mem_map(page, PAGE)
        vm.mem_write(ADT_PAGE, struct.pack('<I', MARKER))
        stage.map(RAM, RAM, 0x4000000)
        stage.map(ADT, ADT_PAGE, PAGE)
        stage.map(ARGS, NEW_ARGS if wrong_args else ARGS, PAGE)
        stage.install_handler(arm=arm_lab)
        self.assertEqual(call(vm, WINDOW, target, 0), 1)
        if repeated:
            self.assertEqual(call(vm, WINDOW, ADT+PAGE, 0), 1)
            vm.reg_write(arm.UC_ARM64_REG_X1, ADT+PAGE)
        # La deuxième lecture, si demandée, provoque une nouvelle faute réelle.
        vm.mem_write(pc, struct.pack('<II', instruction, 0xb940002a if repeated else 0xd503201f))
        vm.reg_write(arm.UC_ARM64_REG_X0, target)
        vm.reg_write(arm.UC_ARM64_REG_X4, pc)
        stage.enable()

    def watch(self):
        vm = self.vm
        self.events = []

        def observe(cpu, pc, size, data):
            if pc == UNLOCK and cpu.reg_read(arm.UC_ARM64_REG_X0) != BHL:
                return
            self.events.append(pc)
            if pc == UNLOCK:
                check_lock(cpu, True)
                self.assertEqual(cpu.mem_read(ACTIVE, 4), struct.pack('<I', int(self.stage.progress() != DONE)))
            if pc == QUARANTINE:
                self.assertEqual(struct.unpack('<qi', cpu.mem_read(BHL, 12)), UNLOCKED)
            if pc == PROXY:
                cpu.emu_stop()

        for pc in (DISPATCH, Linked.handler, RETRY, ABORT, PROXY, EXIT, RETURN, UNLOCK,
                   QUARANTINE, HOST+PARK):
            vm.hook_add(uni.UC_HOOK_CODE, observe, begin=pc, end=pc)

    def terminal(self, reason, start=HOST+ENTER, *, final_args=None):
        vm = self.vm
        self.watch()
        vm.mem_write(WDT, bytes([1]))
        self.assertEqual(vm.mem_read(WFE, 4), struct.pack('<I', 0xd503205f))
        slots = [self.slot(ipa) for ipa in (ADT, ADT+PAGE, ARGS)]
        before = [u64(vm, slot) for slot in slots]
        backing = bytes(vm.mem_read(ADT_PAGE, PAGE))
        vm.emu_start(start, WFE, count=2000000 if start == HOST+CALL else 10000)
        prefix = [DISPATCH, Linked.handler, RETRY]
        first = prefix+[ABORT, EXIT, UNLOCK, RETURN] if reason == REPEATED else []
        self.assertEqual(self.events, first+prefix+[UNLOCK, QUARANTINE, HOST+PARK])
        self.assertEqual(vm.reg_read(PC), WFE)
        self.assertEqual(vm.reg_read(PS) & 0x3df, 0x3c9)
        self.assertEqual(self.stage.progress(), reason)
        self.assertEqual(self.stage.host.shadow[PMCR], 1)
        self.assertTrue(STOP_REGS.keys() <= self.stage.host.seen)
        self.assertEqual(struct.unpack('<qi', vm.mem_read(BHL, 12)), UNLOCKED)
        self.assertEqual(u64(vm, IN_GUEST), 0)
        self.assertEqual(u64(vm, OBSERVED), 1)
        self.assertEqual(vm.mem_read(RENDEZVOUS, 1), bytes([1]))
        self.assertEqual(vm.mem_read(WDT, 1), bytes(1))
        self.assertEqual(vm.mem_read(ADT_PAGE, PAGE), backing)
        if reason == REPEATED:
            before = [ADT_PAGE | 0x7ff, 0, NEW_ARGS | 0x7ff]
        if final_args is not None:
            before[2] = final_args
        self.assertEqual([u64(vm, slot) for slot in slots], before)
        # Les essais de réentrée dirigés commencent après l’arrêt de PrePi.
        if start == HOST+CALL:
            for hook in self.stage.h:
                vm.hook_del(hook)
        for gate in (HOST+ENTER, RETURN):
            self.events.clear()
            vm.emu_start(gate, WFE, count=500)
            self.assertEqual(vm.reg_read(PC), WFE)
            self.assertEqual(self.events, ([RETURN] if gate == RETURN else [])+[HOST+PARK])
        self.stage.check_text()

    def test_prepi_permission(self):
        vm = self.vm = platform_vm(bytes(4096), True, model=Linked.cpu_model)
        relocate(vm, self.image, Linked.profile)
        stage = self.stage = Linked(vm)
        stage.build()
        prepare(vm, FD.read_bytes())
        stage.activate_guest()
        self.assertEqual(u64(vm, self.slot(ADT)), 0)
        vm.mem_write(self.slot(ADT), struct.pack('<Q', ADT_PAGE | 0x73f))
        self.terminal(BAD_ACCESS, HOST+CALL)
        self.assertEqual(vm.cpr_read(3, 4, 5, 2, 0), 0x9389000f)
        self.assertEqual(vm.mem_read(ARGS, PAGE), stage.old)
        self.assertEqual(vm.mem_read(NEW_ARGS, PAGE), stage.new)

    def test_store(self):
        self.setup_guest(instruction=STR)
        self.terminal(BAD_ACCESS)

    def test_other_pc(self):
        self.setup_guest(pc=FAULT_PC+4)
        self.terminal(BAD_PC)

    def test_other_page(self):
        self.setup_guest(target=ADT+PAGE)
        self.terminal(BAD_ADDRESS)

    def test_wrong_source(self):
        self.setup_guest(wrong_args=True)
        self.terminal(BAD_SOURCE)

    def test_second_fault(self):
        self.setup_guest(repeated=True)
        self.terminal(REPEATED)

    def map_failure(self, fail_at, final_args):
        self.setup_guest()
        vm = self.vm
        calls = []
        invalidations = []
        originals = [bytes(vm.mem_read(pa, PAGE)) for pa in (ARGS, NEW_ARGS)]

        def inject(cpu, pc, size, data):
            if pc == TLBI:
                invalidations.append(u64(cpu, self.slot(ARGS)))
                return
            pa = cpu.reg_read(arm.UC_ARM64_REG_X1)
            calls.append((cpu.reg_read(arm.UC_ARM64_REG_X0), pa))
            if len(calls) == fail_at:
                # Laisser hv_window_map_page refuser lui-même une PA non alignée.
                cpu.reg_write(arm.UC_ARM64_REG_X1, pa | 1)

        for pc in (HOST+WINDOW, TLBI):
            vm.hook_add(uni.UC_HOOK_CODE, inject, begin=pc, end=pc)
        self.terminal(MAP_FAILED, final_args=final_args)
        self.assertEqual(calls, [(ARGS, 0), (ARGS, NEW_ARGS), (ADT, ADT_PAGE)][:fail_at])
        self.assertEqual(invalidations, [] if fail_at == 1 else [0])
        self.assertEqual([vm.mem_read(pa, PAGE) for pa in (ARGS, NEW_ARGS)], originals)

    def test_removal_failure(self):
        self.map_failure(1, ARGS | 0x7ff)

    def test_publication_failure(self):
        self.map_failure(2, 0)

    def test_adt_failure(self):
        self.map_failure(3, NEW_ARGS | 0x7ff)

    def test_default_proxy(self):
        self.setup_guest(arm_lab=False)
        self.watch()
        self.vm.emu_start(HOST+ENTER, WFE, count=5000)
        self.assertEqual(self.events, [DISPATCH, Linked.handler, ABORT, PROXY])
        self.assertEqual(self.stage.progress(), 0)
        self.assertEqual(self.vm.mem_read(ACTIVE, 4), bytes(4))

    def test_resume(self):
        self.setup_guest()
        self.vm.emu_start(HOST+ENTER, FAULT_PC+4, count=5000)
        self.assertEqual(self.vm.reg_read(PC), FAULT_PC+4)
        self.assertEqual(self.vm.reg_read(arm.UC_ARM64_REG_X9), MARKER)
        self.assertEqual(self.stage.progress(), DONE)
        check_lock(self.vm, False)
        self.stage.check_text()


if __name__ == '__main__':
    unittest.main()
