"""Après le shell de Mu, injecter un rendez-vous obligatoire avec un ou plusieurs secondaires absents."""
import struct

import smp_recovery as r
import test_mu_psci as p
import test_rv_quarantine as q
from test_mu_halt import COMMITTED, HALT, Stop, REQUESTED, signal
from test_mu_parallel import hook
from mu_boot import arm, require
from mu_console import PC, PS
from mu_handoff import HOST, RESULT, SAVED_SP, STOP, call
from mu_init import CORE_DATA
from mu_stage2 import HCR
from mu_sync import check_lock, u64


def enter(vm, slot):
    require(vm.cpr_read(*p.TPIDR) == slot and vm.reg_read(PS) & 31 == 5, 'état initial EL1')
    vm.reg_write(PS, 0x3c9)
    vm.reg_write(arm.UC_ARM64_REG_SP, u64(vm, HOST+SAVED_SP+8*slot))
    vm.cpr_write(*HCR, vm.cpr_read(*HCR))


class Rendezvous:
    testing = False
    send, log = q.SEND, q.LOG

    def configure(self, missing, requested, sent=()):
        self.missing = missing
        self.requested = requested
        self.to_send = [i for i in requested if i not in sent]
        self.slots = [p.SLOTS[i] for i in self.missing]
        self.absent = sum(1 << slot for slot in self.slots)
        self.extra = []
        self.contacts = []
        self.broadcast = []
        self.retry = []

    def interrupt(self, vm, pc, size, data):
        if not self.testing:
            return super().interrupt(vm, pc, size, data)
        if not self.contacts:
            self.extra.append(signal(vm))
            return
        require(u64(vm, q.MASK) == self.absent, 'masque à la relance')
        self.retry.append(signal(vm))

    def ipi(self, vm, pc, size, data):
        slot = vm.reg_read(q.X0)
        require(slot in p.SLOTS[1:] and vm.mem_read(q.ACTIVE, 1) == b'\1', 'IPI inattendue')
        if vm.mem_read(q.GLOBAL, 1)[0]:
            check_lock(vm, False, self.absent)
            self.broadcast.append(slot)
        else:
            self.contacts.append(slot)
            if slot not in self.slots:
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
        # Ne jamais réémettre les demandes déjà envoyées par Mu.
        for i in self.to_send:
            vm.mem_write(RESULT, struct.pack('<4Q', HALT, self.stage.affinities[i], 0, 0))
            call(vm, 0xd44, RESULT)
            require(u64(vm, RESULT) == 0, 'arrêt supplémentaire refusé')
        require(self.extra == [p.SLOTS[i] for i in self.to_send], 'IPI supplémentaire absente')
        hook(vm, self.ipi, HOST+self.send)
        hook(vm, lambda cpu, *_: cpu.emu_stop(), HOST+q.PARK, HOST+q.PANIC, HOST+self.log)
        vm.ctl_flush_tb()
        call(vm, q.LOCK)
        vm.reg_write(q.LR, STOP)
        vm.emu_start(HOST+q.WAIT, STOP, count=12000000)
        require(vm.reg_read(PC) == HOST+q.PARK and self.contacts == self.broadcast == list(p.SLOTS[1:])
                and self.retry == [p.SLOTS[i] for i in self.requested], 'quarantaine du primaire')
        require(u64(vm, q.OBSERVED) == 1 and u64(vm, q.MISSING) == self.absent and
                vm.mem_read(q.GLOBAL, 4) == struct.pack('<I', 1), 'diagnostic des absents')
        check_lock(vm, False, self.absent)
        for i in range(1, 12):
            if i in self.missing:
                continue
            self.cores[i].until(HOST+q.LOCK, HOST+q.PARK)
            check_lock(vm, False, self.absent)
        require(u64(vm, q.OBSERVED) == self.mask & ~self.absent, 'masque des répondants')
        for i in self.missing:
            slot = p.SLOTS[i]
            expected = REQUESTED if i in self.requested else COMMITTED
            require(r.gate(vm, slot) == expected and vm.mem_read(q.STARTED+slot, 1) == b'\1' and
                    vm.mem_read(CORE_DATA+32*i, 4) == bytes(4), f'faux retrait du CPU {i}')
        self.stage.check_text()
        print('Quarantaine après Mu, CPU absents et réservés', self.missing)


class Isolate(Rendezvous, Stop):
    def __init__(self, stage, ref, image, mode):
        super().__init__(stage, ref, image, 'unconfirmed')
        missing = (9, 10, 11) if mode == 'inflight' else (11,)
        self.configure(missing, missing, sent=(11,))
