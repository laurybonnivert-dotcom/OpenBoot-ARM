"""Arbitrage et isolement dans le code compilé de t6040-smp."""
from pathlib import Path
import struct
import sys
import unittest

import test_mu_psci as p
import smp_recovery as r
from mu_boot import BASE, arm, platform_vm, uni
from mu_console import PC
from mu_handoff import ENTER, HOST, RESULT, STOP, call, load_host, relocate
from mu_init import Init
from mu_start import MPIDR, STARTED, X0
from mu_stop import ACTIVE, OBSERVED
from mu_sync import IN_GUEST, u64


class Guard(Init):
    profile = r.PROFILE


class Fence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load_host(cls.ref, r.PROFILE)

    def setUp(self):
        vm = self.vm = platform_vm(bytes(4096), True, model=Init.cpu_model)
        relocate(vm, self.image, r.PROFILE)
        self.stage = Guard(vm)
        vm.mem_write(STARTED, bytes([1])+bytes(23))
        vm.mem_write(IN_GUEST, struct.pack('<Q', 1))
        self.fault = 8
        self.pause = False
        self.events = []
        for off in (r.SIGNAL, ENTER, 0x1b680, p.CALL4, p.WAIT):
            vm.hook_add(uni.UC_HOOK_CODE, self.observe, begin=HOST+off, end=HOST+off)
        for slot in p.SLOTS[1:]:
            vm.mem_write(MPIDR+64*slot+8, struct.pack('<Q', 1))
        vm.ctl_flush_tb()

    def observe(self, vm, pc, size, data):
        if pc == HOST+r.SIGNAL:
            if self.pause:
                vm.emu_stop()
                return
            slot = vm.reg_read(X0)
            phase, _ = r.signal(vm, slot, self.fault)
            self.events.append((slot, phase))
        elif pc-HOST in (ENTER, 0x1b680):
            vm.emu_stop()
        else:
            self.fail('attente SMP historique atteinte')

    def request(self, fid, cpu, entry=0, context=0):
        self.vm.mem_write(RESULT, struct.pack('<4Q', fid, self.stage.affinities[cpu], entry, context))
        self.assertEqual(call(self.vm, p.SMC, RESULT, limit=200000), 1)
        return struct.unpack('<q', self.vm.mem_read(RESULT, 8))[0]

    def test_isolation(self):
        for cpu, fault in enumerate(r.FAULTS, 1):
            self.fault = fault
            slot = p.SLOTS[cpu]
            self.assertEqual(self.request(p.ON64, cpu, BASE, cpu), -6)
            self.assertEqual(r.gate(self.vm, slot), fault)
            self.assertEqual(self.request(p.INFO64, cpu), 1)
            self.assertEqual(self.request(p.ON64, cpu, BASE+8, 77), -3)
            self.assertEqual(u64(self.vm, r.LAUNCH+40*slot+8), cpu)
            self.assertEqual(u64(self.vm, IN_GUEST), 1)
            self.assertEqual(self.vm.mem_read(STARTED+slot, 1), bytes(1))
        self.stage.check_text()

    def test_late_entry(self):
        vm = self.vm
        self.assertEqual(self.request(p.ON64, 11, BASE, 123), -6)
        caller = vm.context_save()
        slot = p.SLOTS[11]
        vm.cpr_write(*p.TPIDR, slot)
        vm.reg_write(X0, r.LAUNCH+40*slot)
        vm.emu_start(HOST+p.ENTER_SECONDARY, STOP, count=50000)
        self.assertEqual(vm.reg_read(PC), HOST+0x1b680)  # WFE de hv_quarantine_park
        self.assertEqual(u64(vm, OBSERVED), 1 << slot)
        self.assertEqual(vm.mem_read(ACTIVE, 4), bytes(4))
        self.assertEqual(u64(vm, IN_GUEST), 1)
        vm.context_restore(caller)
        vm.ctl_flush_tb()
        self.assertEqual(self.request(p.VERSION, 0), 0x10001)
        self.assertEqual(self.request(p.INFO64, 11), 1)

    def test_busy_mailbox(self):
        addr = MPIDR+64*p.SLOTS[8]+16
        old = struct.pack('<5Q', HOST+p.INIT_SECONDARY, 9, 8, 7, 6)
        self.vm.mem_write(addr, old)
        self.assertEqual(self.request(p.ON64, 8, BASE), -6)
        self.assertEqual(self.vm.mem_read(addr, len(old)), old)
        self.assertFalse(self.events)

    def test_address_width(self):
        self.assertEqual(self.request(p.ON64, 8, 1 << 44), -9)
        self.assertEqual(self.request(p.INFO64, 8), 1)
        self.assertEqual(r.gate(self.vm, p.SLOTS[8]), 0)
        self.assertFalse(self.events)

    def test_overlapping_calls(self):
        # Cinq piles et cinq contextes EL2. Suspendre chaque demande dès sa
        # publication, avant d'autoriser la première réponse. Aucun fil natif.
        vm = self.vm
        callers = {}
        original = vm.context_save()
        self.pause = True
        for cpu in range(7, 12):
            vm.context_restore(original)
            vm.ctl_flush_tb()
            ptr = RESULT+128*cpu
            vm.mem_write(ptr, struct.pack('<4Q', p.ON64, self.stage.affinities[cpu], BASE, cpu))
            vm.reg_write(arm.UC_ARM64_REG_SP, HOST+0xd00000+cpu*0x4000)
            vm.reg_write(X0, ptr)
            vm.reg_write(arm.UC_ARM64_REG_LR, STOP)
            vm.emu_start(HOST+p.SMC, STOP, count=50000)
            self.assertEqual(vm.reg_read(PC), HOST+r.SIGNAL)
            callers[cpu] = vm.context_save()
        self.pause = False
        vm.context_restore(original)
        vm.ctl_flush_tb()
        for cpu in callers:
            self.assertEqual(self.request(p.INFO64, cpu), 2)
            self.assertEqual(self.request(p.ON64, cpu, BASE, 99), -5)
        for cpu in reversed(callers):
            vm.context_restore(callers[cpu])
            vm.ctl_flush_tb()
            self.fault = 8 if cpu == 10 else 0
            vm.emu_start(HOST+r.SIGNAL, STOP, count=200000)
            self.assertEqual(vm.reg_read(PC), STOP)
            self.assertEqual(struct.unpack('<q', vm.mem_read(RESULT+128*cpu, 8))[0],
                             -6 if cpu == 10 else 0)
            self.assertEqual(u64(vm, r.LAUNCH+40*p.SLOTS[cpu]+8), cpu)
        vm.context_restore(original)
        vm.ctl_flush_tb()
        for cpu in callers:
            self.assertEqual(self.request(p.INFO64, cpu), 1 if cpu == 10 else 2)
        self.assertEqual(u64(vm, IN_GUEST), 1)
        self.assertEqual(len(self.events), 15)


if __name__ == '__main__':
    Fence.ref = Path(sys.argv.pop(1))
    unittest.main()
