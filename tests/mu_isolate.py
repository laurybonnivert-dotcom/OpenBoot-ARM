"""Après le shell de Mu, injecter un rendez-vous obligatoire avec le CPU 11 absent."""
import struct

import smp_recovery as r
import test_mu_psci as p
import test_rv_quarantine as q
from test_mu_halt import Stop, REQUESTED, signal
from test_mu_parallel import hook
from mu_boot import arm, require
from mu_console import PC, PS
from mu_handoff import HOST, SAVED_SP, STOP, call
from mu_init import CORE_DATA
from mu_stage2 import HCR
from mu_sync import check_lock, u64

ABSENT = 1 << q.TARGET


def enter(vm, slot):
    require(vm.cpr_read(*p.TPIDR) == slot and vm.reg_read(PS) & 31 == 5, 'état initial EL1')
    vm.reg_write(PS, 0x3c9)
    vm.reg_write(arm.UC_ARM64_REG_SP, u64(vm, HOST+SAVED_SP+8*slot))
    vm.cpr_write(*HCR, vm.cpr_read(*HCR))


class Isolate(Stop):
    testing = False
    send, log = q.SEND, q.LOG

    def __init__(self, stage, ref, image, mode):
        super().__init__(stage, ref, image, 'unconfirmed')
        self.contacts = []
        self.broadcast = []
        self.retry = []

    def interrupt(self, vm, pc, size, data):
        if not self.testing:
            return super().interrupt(vm, pc, size, data)
        require(u64(vm, q.MASK) == ABSENT, 'masque à la relance')
        self.retry.append(signal(vm))

    def ipi(self, vm, pc, size, data):
        slot = vm.reg_read(q.X0)
        require(slot in p.SLOTS[1:] and vm.mem_read(q.ACTIVE, 1) == b'\1', 'IPI inattendue')
        if vm.mem_read(q.GLOBAL, 1)[0]:
            check_lock(vm, False, ABSENT)
            self.broadcast.append(slot)
        else:
            self.contacts.append(slot)
            if slot != q.TARGET:
                # La livraison est simulée. Chaque répondant attend ensuite bhl.
                enter(self.cores[p.SLOTS.index(slot)].vm, slot)
                vm.mem_write(q.MASK, struct.pack('<Q', u64(vm, q.MASK) & ~(1 << slot)))
        vm.reg_write(PC, vm.reg_read(q.LR))

    def isolate(self):
        vm = self.vm
        self.testing = True
        check_lock(vm, False, self.mask)
        enter(vm, 0)
        vm.mem_write(q.MASK, struct.pack('<Q', self.mask & ~1))
        hook(vm, self.ipi, HOST+self.send)
        hook(vm, lambda cpu, *_: cpu.emu_stop(), HOST+q.PARK, HOST+q.PANIC, HOST+self.log)
        vm.ctl_flush_tb()
        call(vm, q.LOCK)
        vm.reg_write(q.LR, STOP)
        vm.emu_start(HOST+q.WAIT, STOP, count=12000000)
        require(vm.reg_read(PC) == HOST+q.PARK and self.contacts == self.broadcast == list(p.SLOTS[1:])
                and self.retry == [q.TARGET], 'quarantaine du primaire')
        require(u64(vm, q.OBSERVED) == 1 and u64(vm, q.MISSING) == ABSENT and
                vm.mem_read(q.GLOBAL, 4) == struct.pack('<I', 1), 'diagnostic des absents')
        check_lock(vm, False, ABSENT)
        for i in range(1, 11):
            self.cores[i].until(HOST+q.LOCK, HOST+q.PARK)
            check_lock(vm, False, ABSENT)
        require(u64(vm, q.OBSERVED) == self.mask & ~ABSENT and r.gate(vm, q.TARGET) == REQUESTED and
                vm.mem_read(q.STARTED+q.TARGET, 1) == b'\1' and
                vm.mem_read(CORE_DATA+32*11, 4) == bytes(4), 'faux retrait du CPU 11')
        self.stage.check_text()
        print('Quarantaine après Mu, 11 CPU au WFE, CPU 11 absent et réservé')
