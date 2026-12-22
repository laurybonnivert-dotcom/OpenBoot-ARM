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
UNLOCK, QUARANTINE, WFE = HOST+0x5f9dc, HOST+0x1b688, HOST+0x1b680
WDT, RENDEZVOUS = HOST+0xba8c29, HOST+0x109908
LDR, STR, MARKER = 0xb9400009, 0xb9000009, 0x81423105
DONE, REPEATED, BAD_ACCESS, BAD_ADDRESS, BAD_PC, PRESENT, MAP_FAILED, BAD_SOURCE = range(2, 10)
RESTORE_FAILED, VERIFY_FAILED, HANDLER_FAILED = range(10, 13)
REMOVE, PUBLISH, MAP_ADT, RESTORE = (ARGS, 0), (ARGS, NEW_ARGS), (ADT, ADT_PAGE), (ARGS, ARGS)
NORMAL = [REMOVE, PUBLISH, MAP_ADT]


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
                    repeated=False, wrong_args=False, retry=False):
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
        stage.install_handler(arm=arm_lab, retry=retry)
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
        if reason == HANDLER_FAILED:
            prefix.append(ABORT)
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
        prepare(vm, FD.read_bytes(), profile=Linked.profile)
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

    def inject_failures(self, failures):
        self.calls = []
        self.invalidations = []
        self.descriptors = []

        def inject(cpu, pc, size, data):
            check_lock(cpu, True)
            args = u64(cpu, self.slot(ARGS))
            adt = u64(cpu, self.slot(ADT))
            if pc == TLBI:
                self.invalidations.append((args, adt))
                return
            pa = cpu.reg_read(arm.UC_ARM64_REG_X1)
            self.descriptors.append((args, adt))
            self.calls.append((cpu.reg_read(arm.UC_ARM64_REG_X0), pa))
            if len(self.calls) in failures:
                # Laisser hv_window_map_page refuser lui-même une PA non alignée.
                cpu.reg_write(arm.UC_ARM64_REG_X1, pa | 1)

        for pc in (HOST+WINDOW, TLBI):
            self.vm.hook_add(uni.UC_HOOK_CODE, inject, begin=pc, end=pc)

    def map_failure(self, failures, expected, tlbis, *, retry=False, remaining=None):
        self.setup_guest(retry=retry)
        vm = self.vm
        originals = [bytes(vm.mem_read(pa, PAGE)) for pa in (ARGS, NEW_ARGS)]
        self.inject_failures(failures)
        reason = MAP_FAILED if remaining is None else RESTORE_FAILED
        self.terminal(reason, final_args=remaining)
        self.assertEqual(self.calls, expected)
        self.assertEqual(self.invalidations, [(0, 0)]*tlbis)
        self.assertEqual([vm.mem_read(pa, PAGE) for pa in (ARGS, NEW_ARGS)], originals)

    def test_removal_failure(self):
        self.map_failure({1}, [REMOVE], 0)

    def test_publication_failure(self):
        self.map_failure({2}, [REMOVE, PUBLISH, RESTORE], 1)

    def test_adt_failure(self):
        self.map_failure({3}, NORMAL+[REMOVE, RESTORE], 2)

    def test_restore_cannot_remove_new(self):
        self.map_failure({3, 4}, NORMAL+[REMOVE], 1, retry=True, remaining=NEW_ARGS | 0x7ff)

    def test_restore_cannot_publish_old(self):
        self.map_failure({3, 5}, NORMAL+[REMOVE, RESTORE], 2, retry=True, remaining=0)

    def test_persistent_failure(self):
        # Une panne à chacune des trois étapes, sur les deux tentatives.
        paths = [[REMOVE], [REMOVE, PUBLISH, RESTORE], NORMAL+[REMOVE, RESTORE]]
        for i, first in enumerate(paths):
            for j, second in enumerate(paths):
                with self.subTest(first=i+1, second=j+1):
                    self.map_failure({i+1, len(first)+j+1}, first+second, i+j, retry=True)
                    self.assertEqual(self.descriptors[len(first)], (ARGS | 0x7ff, 0))

    def test_retry_after_publication_failure(self):
        self.setup_guest(retry=True)
        self.inject_failures({2})
        self.watch()
        self.vm.emu_start(HOST+ENTER, FAULT_PC+4, count=10000)
        self.assertEqual(self.vm.reg_read(PC), FAULT_PC+4)
        self.assertEqual(self.vm.reg_read(arm.UC_ARM64_REG_X9), MARKER)
        self.assertEqual(self.calls, [REMOVE, PUBLISH, RESTORE]+NORMAL)
        self.assertEqual(self.descriptors[3], (ARGS | 0x7ff, 0))
        self.assertEqual(self.invalidations, [(0, 0)]*2)
        self.assertEqual(self.events, [DISPATCH, Linked.handler, RETRY, ABORT, EXIT, UNLOCK, RETURN])
        self.assertEqual(self.stage.progress(), DONE)
        check_lock(self.vm, False)
        self.stage.check_text()

    def test_retry_denied_on_permission(self):
        self.setup_guest(retry=True)
        self.vm.mem_write(self.slot(ADT), struct.pack('<Q', ADT_PAGE | 0x73f))
        self.inject_failures(set())
        self.terminal(BAD_ACCESS)
        self.assertEqual(self.calls, [])

    def test_nonzero_invalid_slot(self):
        self.setup_guest(retry=True)
        self.vm.mem_write(self.slot(ADT), struct.pack('<Q', 0x400))
        self.inject_failures(set())
        self.terminal(BAD_SOURCE)
        self.assertEqual(self.calls, [])

    def test_foreign_mapping_preserved(self):
        self.setup_guest(retry=True)
        self.inject_failures({3})
        foreign = NEW_ARGS | 0x77f

        def change(cpu, pc, size, data):
            if cpu.reg_read(arm.UC_ARM64_REG_X0) == ADT:
                cpu.mem_write(self.slot(ARGS), struct.pack('<Q', foreign))

        self.vm.hook_add(uni.UC_HOOK_CODE, change, begin=HOST+WINDOW, end=HOST+WINDOW)
        self.terminal(RESTORE_FAILED, final_args=foreign)
        self.assertEqual(self.calls, NORMAL)

    def test_verification_failure_no_retry(self):
        self.setup_guest(retry=True)
        self.inject_failures(set())
        injected = []
        slot_check = HOST+0x76adc  # ob_lab_slot_is, image épinglée

        def reject_once(cpu, pc, size, data):
            if len(self.calls) == 3 and not injected:
                injected.append(cpu.reg_read(arm.UC_ARM64_REG_X0))
                cpu.reg_write(arm.UC_ARM64_REG_X0, 0)
                cpu.reg_write(PC, cpu.reg_read(arm.UC_ARM64_REG_LR))

        self.vm.hook_add(uni.UC_HOOK_CODE, reject_once, begin=slot_check, end=slot_check)
        self.terminal(VERIFY_FAILED)
        self.assertEqual(injected, [ADT])
        self.assertEqual(self.calls, NORMAL+[(ADT, 0), REMOVE, RESTORE])

    def test_handler_failure_after_mapping(self):
        self.setup_guest(retry=True)
        self.inject_failures(set())

        def reject(cpu, pc, size, data):
            # Simuler un rejet tardif de hv_handle_dabort après les deux publications.
            cpu.reg_write(arm.UC_ARM64_REG_X0, 0)
            cpu.reg_write(PC, cpu.reg_read(arm.UC_ARM64_REG_LR))

        self.vm.hook_add(uni.UC_HOOK_CODE, reject, begin=ABORT, end=ABORT)
        self.terminal(HANDLER_FAILED)
        self.assertEqual(self.calls, NORMAL+[(ADT, 0), REMOVE, RESTORE])
        self.assertEqual(self.invalidations, [(0, 0), (NEW_ARGS | 0x7ff, 0), (0, 0)])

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
