"""Contrôles directs de la commande privée, après compilation du profil."""
from pathlib import Path
import struct
import sys
import unittest

import smp_recovery as r
import test_mu_admission as a
import test_mu_psci as p
from test_mu_halt import HALT, HALTED, Halt, IPI, REQUESTED, signal
from test_mu_parallel import hook
from test_mu_pending import DeadlineFixture, SMC_ENTRY
from mu_boot import BASE, arm
from mu_console import PC
from mu_handoff import HOST, RESULT, STOP, call
from mu_retry import RETURN
from mu_start import X0
from mu_stop import OBSERVED
from mu_sync import IN_GUEST, u64


RENDEZVOUS, WAKE, PANIC = HOST+0x18edc, HOST+0x5a338, HOST+0x18fbc
RENDEZVOUS_ACTIVE = HOST+0x109908


class Retire(DeadlineFixture):
    firmware = Halt
    clock_type = a.ActiveClock
    stops = (*a.Admission.stops, IPI)
    admit = a.Admission.admit
    finish = a.Admission.finish

    def setUp(self):
        super().setUp()
        self.ipis = []

    def observe(self, vm, pc, size, data):
        if pc == IPI:
            self.ipis.append(signal(vm))
        else:
            super().observe(vm, pc, size, data)

    def commit(self, cpu):
        self.start_cpu(cpu)
        self.finish(cpu, self.admit(cpu), True)

    def test_bad_arguments(self):
        self.commit(11)
        for args in [(self.stage.affinities[11], 1, 0), (self.stage.affinities[11], 0, 1),
                     (0x10204, 0, 0), (0x100010203, 0, 0)]:
            self.vm.mem_write(RESULT, struct.pack('<4Q', HALT, *args))
            self.assertEqual(call(self.vm, SMC_ENTRY, RESULT), 1)
            self.assertEqual(struct.unpack('<q', self.vm.mem_read(RESULT, 8))[0], -2)
        self.assertEqual(self.ipis, [])

    def test_wrong_cpu(self):
        self.commit(11)
        self.assertEqual(self.request(HALT, 0), -3)
        self.vm.cpr_write(*p.TPIDR, p.SLOTS[7])
        self.assertEqual(self.request(HALT, 11), -3)
        self.assertEqual(self.ipis, [])

    def test_before_commit(self):
        self.assertEqual(self.request(HALT, 1), -3)
        self.start_cpu(1)
        self.assertEqual(self.request(HALT, 1), -3)
        ctx = self.admit(1)
        self.assertEqual(self.request(HALT, 1), -3)
        self.finish(1, ctx, True)
        self.assertEqual(self.ipis, [])

    def test_no_reply(self):
        self.commit(11)
        slot = p.SLOTS[11]
        self.assertEqual(self.request(HALT, 11), 0)
        self.clock.now += 3600*self.clock.hz
        self.assertEqual(self.request(HALT, 11), -3)
        self.assertEqual(self.ipis, [slot])
        self.assertEqual(self.request(p.INFO64, 11), 0)
        self.assertEqual(r.gate(self.vm, slot), REQUESTED)
        self.assertEqual(u64(self.vm, IN_GUEST), 1 | (1 << slot))
        self.assertEqual(u64(self.vm, OBSERVED), 0)

    def rendezvous(self, reply):
        vm, slot = self.vm, p.SLOTS[11]
        self.commit(11)
        self.assertEqual(self.request(HALT, 11), 0)
        # Simuler la sortie du primaire de l'invité avant le rendez-vous.
        vm.mem_write(IN_GUEST, struct.pack('<Q', 1 << slot))
        hook(vm, self.observe, WAKE, PANIC)
        vm.reg_write(arm.UC_ARM64_REG_LR, STOP)
        vm.emu_start(RENDEZVOUS, STOP, count=50000)
        self.assertEqual(vm.reg_read(PC), WAKE)
        self.assertEqual(vm.reg_read(X0), slot)
        self.assertEqual(vm.mem_read(RENDEZVOUS_ACTIVE, 1), b'\x01')
        if reply:
            caller = vm.context_save()
            vm.cpr_write(*p.TPIDR, slot)
            vm.reg_write(arm.UC_ARM64_REG_SP, HOST+0xd00000+slot*0x4000)
            vm.emu_start(RETURN, STOP, count=50000)
            self.assertEqual(vm.reg_read(PC), a.PARK)
            vm.context_restore(caller)
            vm.ctl_flush_tb()
        # Seul l'envoi matériel est remplacé. L'attente est celle de m1n1.
        vm.emu_start(vm.reg_read(arm.UC_ARM64_REG_LR), STOP, count=12000000)
        self.assertEqual(vm.reg_read(PC), STOP if reply else PANIC)
        if not reply:
            self.assertIn(b'Failed to rendezvous', bytes(vm.mem_read(vm.reg_read(X0), 64)))
        self.assertEqual(u64(vm, IN_GUEST), 0 if reply else 1 << slot)
        self.assertEqual(u64(vm, OBSERVED), 1 << slot if reply else 0)
        self.assertEqual(vm.mem_read(RENDEZVOUS_ACTIVE, 1), bytes([not reply]))

    def test_rendezvous_with_reply(self):
        self.rendezvous(True)

    def test_rendezvous_without_reply(self):
        self.rendezvous(False)

    def test_multiple_returns(self):
        vm = self.vm
        for cpu in (1, 7, 11):
            self.commit(cpu)
            self.assertEqual(self.request(HALT, cpu), 0)
        self.assertEqual(self.ipis, [p.SLOTS[i] for i in (1, 7, 11)])
        parked = 0
        for cpu in (7, 11, 1):
            slot = p.SLOTS[cpu]
            caller = vm.context_save()
            vm.cpr_write(*p.TPIDR, slot)
            vm.reg_write(arm.UC_ARM64_REG_SP, HOST+0xd00000+slot*0x4000)
            vm.emu_start(RETURN, STOP, count=50000)
            self.assertEqual(vm.reg_read(PC), a.PARK)
            parked |= 1 << slot
            self.assertEqual(u64(vm, OBSERVED), parked)
            self.assertEqual(r.gate(vm, slot), HALTED)
            vm.context_restore(caller)
            vm.ctl_flush_tb()
            self.assertEqual(self.request(p.INFO64, cpu), 1)
            self.assertEqual(self.request(HALT, cpu), -3)
            self.assertEqual(self.request(p.ON64, cpu, BASE, 99), -3)
        self.assertEqual(u64(vm, IN_GUEST), 1)


if __name__ == '__main__':
    Retire.ref = Path(sys.argv.pop(1))
    unittest.main()
