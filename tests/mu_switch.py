"""Injecter une commutation facultative sous le verrou EL2 pendant un SMC de Mu."""
import struct

import smp_recovery as r
import test_mu_psci as p
from test_mu_halt import Stop, REQUESTED, signal
from test_mu_parallel import hook
from test_mu_smc import PSCI
from test_rendezvous_el2 import ACTIVE, IPI, LR, SWITCH, WANT, X0
from mu_boot import require
from mu_console import PC
from mu_handoff import HOST, call
from mu_sync import BHL, IN_GUEST, LOCKED, check_lock, u64

LOCK, UNLOCK = 0x60500, 0x605c0
MISSING = 1 << p.SLOTS[11]


class Switch(Stop):
    def __init__(self, stage, ref, image, mode):
        super().__init__(stage, ref, image, 'unconfirmed')
        self.paused = False
        self.sent_to = []
        self.retries = []
        self.cancelled = False
        hook(self.vm, self.deliver, IPI)
        self.vm.ctl_flush_tb()

    def locked(self, vm, active):
        require(struct.unpack('<qi', vm.mem_read(BHL, 12)) == LOCKED and
                vm.mem_read(ACTIVE, 1) == bytes([active]) and
                vm.mem_read(WANT, 4) == struct.pack('<i', -1), 'état du proxy EL2')

    def deliver(self, vm, pc, size, data):
        self.locked(vm, True)
        slot = vm.reg_read(X0)
        require(self.paused and slot in p.SLOTS[1:] and slot not in self.sent_to,
                'IPI hors rendez-vous ou en double')
        self.sent_to.append(slot)
        # Les dix répondants quittent virtuellement EL1 et attendent le verrou.
        mask = u64(vm, IN_GUEST)
        require(mask & (1 << slot) and mask & MISSING, 'masque avant réponse')
        if slot != p.SLOTS[11]:
            vm.mem_write(IN_GUEST, struct.pack('<Q', mask & ~(1 << slot)))
        vm.reg_write(PC, vm.reg_read(LR))

    def interrupt(self, vm, pc, size, data):
        if not self.paused:
            return super().interrupt(vm, pc, size, data)
        self.locked(vm, True)
        require(u64(vm, IN_GUEST) == MISSING, 'absent incorrect à la relance')
        self.retries.append(signal(vm))

    def observe(self, vm, pc, size, data):
        if pc == PSCI and len(self.calls) == 52 and not self.cancelled:
            require(self.request == (p.INFO64, self.stage.affinities[11], 0, 0),
                    'consultation après arrêt')
            self.paused = True
            vm.emu_stop()
            return
        super().observe(vm, pc, size, data)

    def advance(self):
        super().advance()
        if not self.paused:
            return
        # Le SMC est traité sans bhl. Suspendre cette voie avant PSCI et
        # simuler une entrée distincte du proxy sur le CPU 0, sans client USB.
        vm = self.vm
        require(vm.reg_read(PC) == PSCI, 'point de suspension du SMC')
        check_lock(vm, False, self.mask)
        saved = vm.context_save()
        vm.mem_write(IN_GUEST, struct.pack('<Q', self.mask & ~1))
        call(vm, LOCK, BHL)
        self.locked(vm, False)
        result = call(vm, SWITCH-HOST, p.SLOTS[1], limit=12000000)
        self.locked(vm, False)
        require(result == 0 and self.sent_to == list(p.SLOTS[1:]) and
                self.retries == [p.SLOTS[11]] and u64(vm, IN_GUEST) == MISSING and
                r.gate(vm, p.SLOTS[11]) == REQUESTED, 'commutation non annulée')
        call(vm, UNLOCK, BHL)
        check_lock(vm, False, MISSING)
        # Simuler le retour du primaire et des dix répondants, jamais celui du CPU 11.
        replies = sum(1 << slot for slot in self.sent_to if slot != p.SLOTS[11])
        vm.mem_write(IN_GUEST, struct.pack('<Q', u64(vm, IN_GUEST) | replies | 1))
        vm.context_restore(saved)
        vm.ctl_flush_tb()
        self.paused = False
        self.cancelled = True

    def run(self, entry):
        super().run(entry)
        require(self.cancelled and not self.paused, 'commutation non exercée')
        print('Commutation vers CPU 1 refusée, CPU 11 réservé après une relance')
