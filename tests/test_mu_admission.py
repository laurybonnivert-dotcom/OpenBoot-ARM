"""Contrôle du dernier arbitrage EL2 et du réveil tardif sur t6040-active."""
from pathlib import Path
import struct
import sys
import unittest

import test_mu_psci as p
import smp_recovery as r
from test_mu_active import (Active, ActiveClock, ADMITTED, ADMISSION_EXPIRED,
                            COMMITTED, FINISH, PARK)
from test_mu_pending import DeadlineFixture
from mu_boot import BASE, arm, uni
from mu_console import PC
from mu_handoff import ERET, HOST, RESULT, STOP
from mu_init import CORE_DATA
from mu_start import STARTED, X0
from mu_stop import ACTIVE, OBSERVED
from mu_sync import IN_GUEST, u64

TICK, AFTER_TICK = HOST+0x1953c, HOST+0x19558
ARM_ENTRY = HOST+0xaa8


class Admission(DeadlineFixture):
    firmware = Active
    clock_type = ActiveClock
    stops = (AFTER_TICK, PARK, HOST+ERET)

    def admit(self, cpu):
        vm, slot = self.vm, p.SLOTS[cpu]
        caller = vm.context_save()
        vm.cpr_write(*p.TPIDR, slot)
        vm.reg_write(arm.UC_ARM64_REG_SP, HOST+0xd00000+slot*0x4000)
        vm.reg_write(X0, r.LAUNCH+40*slot)
        stop = vm.hook_add(uni.UC_HOOK_CODE, self.observe, begin=FINISH, end=FINISH)
        vm.emu_start(HOST+p.ENTER_SECONDARY, STOP, count=50000)
        vm.hook_del(stop)
        self.assertEqual(vm.reg_read(PC), FINISH)
        self.assertEqual(r.gate(vm, slot), ADMITTED)
        self.assertEqual(vm.mem_read(STARTED+slot, 1), bytes(1))
        self.assertEqual(vm.mem_read(CORE_DATA+32*cpu, 4), struct.pack('<I', 2))
        context = vm.context_save()
        vm.context_restore(caller)
        vm.ctl_flush_tb()
        return context

    def finish(self, cpu, context, allowed):
        vm, slot = self.vm, p.SLOTS[cpu]
        caller = vm.context_save()
        observed = u64(vm, OBSERVED)
        vm.context_restore(context)
        vm.ctl_flush_tb()
        vm.emu_start(FINISH, STOP, count=50000)
        self.assertEqual(vm.reg_read(PC), HOST+ERET if allowed else PARK)
        self.assertEqual(r.gate(vm, slot), COMMITTED if allowed else ADMISSION_EXPIRED)
        self.assertEqual(vm.mem_read(STARTED+slot, 1), bytes([allowed]))
        self.assertEqual(bool(u64(vm, IN_GUEST) & (1 << slot)), allowed)
        self.assertEqual(vm.mem_read(ACTIVE, 4), bytes(4))
        if allowed:
            self.assertEqual(vm.cpr_read(3, 4, 4, 0, 1), BASE)
            self.assertEqual(tuple(vm.reg_read(X0+i) for i in range(5)), (cpu, 0, 0, 0, BASE))
        else:
            self.assertEqual(u64(vm, OBSERVED), observed | (1 << slot))
        vm.context_restore(caller)
        vm.ctl_flush_tb()

    def test_expire_without_tick_or_query(self):
        self.start_cpu(8)
        ctx = self.admit(8)
        self.clock.now += self.clock.hz
        self.finish(8, ctx, False)
        self.assertEqual(self.request(p.INFO64, 8), 1)
        self.assertEqual(self.request(p.ON64, 8, BASE, 99), -3)

    def test_independent_deadlines(self):
        self.start_cpu(7)
        self.start_cpu(11)
        first = self.admit(7)
        self.clock.now += self.clock.hz-1
        second = self.admit(11)
        self.clock.now += 1
        self.vm.emu_start(TICK, STOP, count=50000)
        self.assertEqual(self.vm.reg_read(PC), AFTER_TICK)
        self.assertEqual(self.pets, 1)
        self.assertEqual(r.gate(self.vm, p.SLOTS[7]), ADMISSION_EXPIRED)
        self.assertEqual(r.gate(self.vm, p.SLOTS[11]), ADMITTED)
        self.finish(11, second, True)
        self.finish(7, first, False)
        self.assertEqual(u64(self.vm, IN_GUEST), 1 | (1 << p.SLOTS[11]))

    def sweep(self, stalled):
        vm = self.vm
        for cpu in range(1, 12):
            self.start_cpu(cpu)
        snapshots = {cpu: self.admit(cpu) for cpu in range(1, 12)}
        healthy = snapshots.keys() - stalled
        for cpu in sorted(healthy):
            self.finish(cpu, snapshots[cpu], True)
        self.clock.now += self.clock.hz
        vm.emu_start(TICK, STOP, count=50000)
        self.assertEqual(vm.reg_read(PC), AFTER_TICK)
        self.assertEqual(self.pets, 1)
        # Relever les onze états avant tout autre SMC, qui déclencherait un second balayage.
        for cpu in snapshots:
            slot = p.SLOTS[cpu]
            self.assertEqual(r.gate(vm, slot), ADMISSION_EXPIRED if cpu in stalled else COMMITTED)
            self.assertEqual(vm.mem_read(CORE_DATA+32*cpu, 4), struct.pack('<I', cpu in stalled))
        for cpu in sorted(stalled, reverse=True):
            self.assertEqual(self.request(p.ON64, cpu, BASE, 1000), -3)
            self.finish(cpu, snapshots[cpu], False)
        self.assertEqual(u64(vm, IN_GUEST), 1 | sum(1 << p.SLOTS[i] for i in healthy))
        self.assertEqual(u64(vm, OBSERVED), sum(1 << p.SLOTS[i] for i in stalled))
        self.assertEqual(self.request(p.VERSION, 0), 0x10001)

    def test_all_stalled(self):
        self.sweep(set(range(1, 12)))

    def test_alternating_stalls(self):
        self.sweep({1, 3, 5, 7, 9, 11})

    def test_cluster_stalled(self):
        self.sweep({4, 5, 6, 7})

    def test_duplicate_preserves_deadline(self):
        self.start_cpu(10)
        ctx = self.admit(10)
        self.clock.now += self.clock.hz-1
        self.assertEqual(self.request(p.ON64, 10, BASE+8, 999), -5)
        self.clock.now += 1
        self.assertEqual(self.request(p.INFO64, 10), 1)
        self.assertEqual(u64(self.vm, r.LAUNCH+40*p.SLOTS[10]+8), 10)
        self.finish(10, ctx, False)

    def test_no_forced_off_before_eret(self):
        self.start_cpu(9)
        ctx = self.admit(9)
        self.clock.now += self.clock.hz-1
        self.finish(9, ctx, True)
        self.clock.now += self.clock.hz*2
        self.assertEqual(self.request(p.INFO64, 9), 0)
        self.assertEqual(self.request(p.ON64, 9, BASE), -4)
        self.assertEqual(r.gate(self.vm, p.SLOTS[9]), COMMITTED)

    def test_primary_arm_does_not_extend_admission(self):
        vm = self.vm
        stop = vm.hook_add(uni.UC_HOOK_CODE, self.observe, begin=ARM_ENTRY, end=ARM_ENTRY)
        vm.mem_write(RESULT, struct.pack('<4Q', p.ON64, self.stage.affinities[1], BASE, 1))
        vm.reg_write(X0, RESULT)
        vm.reg_write(arm.UC_ARM64_REG_LR, STOP)
        vm.emu_start(HOST+0x9c0, STOP, count=200000)
        self.assertEqual(vm.reg_read(PC), ARM_ENTRY)
        vm.hook_del(stop)
        ctx = self.admit(1)
        self.clock.now += self.clock.hz-1
        vm.emu_start(ARM_ENTRY, STOP, count=50000)
        self.assertEqual(vm.reg_read(PC), STOP)
        self.assertEqual(u64(vm, RESULT), 0)
        self.clock.now += 1
        self.finish(1, ctx, False)


if __name__ == '__main__':
    Admission.ref = Path(sys.argv.pop(1))
    unittest.main()
