"""Perdre un signal CNTP ou cesser de réarmer après EOIR pendant la charge."""
import ctypes
import signal
import struct
import sys
import threading
import time

from test_psci_timer import Counter, PeriodicCore, Platform, TimedLoad, timer
import smp_recovery as recovery
import test_mu_psci as p
from test_mu_active import COMMITTED
from test_mu_halt import HALT, HALTED, IPI, REQUESTED, signal as send_ipi
from test_mu_parallel import Shared, hook
from test_mu_smc import ROUTE
from mu_boot import COMMANDS, require
from mu_console import PC, PS
from mu_handoff import HOST, main
from mu_layout import site
from mu_retry import RETURN
from mu_start import STARTED
from mu_stop import ACTIVE, OBSERVED
from mu_sync import BHL, IN_GUEST, UNLOCKED, check_lock, u64

PARK = HOST+site(0x18e5c)
LOSS = timer.base.uclib.uc_ob_loss
LOSS.argtypes = [ctypes.c_void_p, ctypes.c_uint]
LOSS.restype = ctypes.c_uint64


def reject_global(vm, pc, size, data):
    raise ValueError(f'rendez-vous ou quarantaine globale à {pc-HOST:#x}')


# hv_rendezvous et hv_quarantine_guest dans le profil t6040-timer épinglé.
GLOBAL = (HOST+0x18f00, HOST+0x19314)


class WatchedCounter(Counter):
    recovered = 0
    previous = None
    max_gap = 0

    def observe(self, vm, pc, size, data):
        if self.phase == 0:
            now = time.monotonic()
            if self.previous is not None:
                self.max_gap = max(self.max_gap, now-self.previous)
            self.previous = now
        if self.phase == 0 and not self.recovered:
            lost = LOSS(vm._uch, 0)
            if lost:
                # Le premier signal après la perte doit présenter la même échéance.
                require(vm.cpr_read(*timer.CVAL) == lost, 'échéance perdue sans reprise')
                self.recovered = lost
        super().observe(vm, pc, size, data)


class WatchedCore(PeriodicCore):
    armed = False

    def prepare_timer(self, client):
        self.counter = WatchedCounter(self.vm, self.slot, self.page+0xa80)
        require(self.vm.mem_read(PARK, 4) == struct.pack('<I', 0xd503205f), 'attente EL2')
        hook(self.vm, reject_global, *GLOBAL)
        hook(self.vm, lambda cpu, *_: cpu.emu_stop(), PARK)

    def advance_timer(self, client):
        vm = self.vm
        target = self.cpu == client.target
        if target and client.inject.is_set() and not self.armed:
            self.armed = True
            self.before = self.counter.total
            require(self.before >= 2, 'panne avant les interruptions périodiques')
            if client.stall:
                vm.mem_write(self.page+184, struct.pack('<Q', 1))
            else:
                require(not LOSS(vm._uch, 1), 'signal déjà perdu')
        # Seul le fil de la cible commande sa ligne. La première entrée EL2
        # doit traiter la demande sans écrire PC, SPSR ou ELR depuis le banc.
        deliver = target and client.ipi.is_set() and not client.expect_timeout
        if deliver:
            timer.base.LINE(vm._uch, 1)
        super().advance_timer(client)
        if deliver:
            timer.base.LINE(vm._uch, 0)
            self.counter.verify(vm)
            require(vm.reg_read(PC) == PARK and vm.reg_read(PS) & 0x3cf == 0x3c9 and
                    recovery.gate(vm, self.slot) == HALTED and
                    vm.cpr_read(*timer.CTL) == 7 and
                    self.counter.total == u64(vm, self.page+176) == u64(vm, self.page+192) and
                    u64(vm, OBSERVED) == 1 << self.slot, 'retrait EL2 incomplet')
            self.snapshot = bytes(vm.mem_read(self.page, 4096))
            client.parked.set()
            return False
        require(vm.reg_read(PC) != PARK, 'retrait spontané')
        return True


class Watch(TimedLoad):
    core_type = WatchedCore

    def __init__(self, stage, ref, image, seconds, target, mode):
        super().__init__(stage, ref, image, seconds)
        self.target, self.stall = target, mode != 'loss'
        self.expect_timeout = mode == 'withhold'
        self.inject, self.ipi, self.parked = (threading.Event() for _ in range(3))
        self.ipis = []
        self.after = 0
        self.full = sum(1 << slot for slot in p.SLOTS)
        self.bit = 1 << p.SLOTS[target]
        hook(self.vm, self.interrupt, IPI)
        hook(self.vm, reject_global, *GLOBAL)

    def expect_tick(self, cpu):
        return not (cpu == self.target and self.stall and self.inject.is_set() and
                    u64(self.vm, self.pages[cpu]+192))

    def participating(self, cpu):
        return cpu != self.target or not self.parked.is_set()

    def check_sample(self, current):
        super().check_sample(current)
        if self.samples == 2:
            self.inject.set()
            self.initial = current[self.target]
        primary = self.pages[0]
        if u64(self.vm, primary+216):
            require(self.parked.is_set() and u64(self.vm, IN_GUEST) == self.full ^ self.bit and
                    not any(self.vm.mem_read(ACTIVE, 4)), 'retrait non confirmé')
            self.after += 1
        if self.parked.is_set():
            c = self.cores[self.target]
            require(c.snapshot == self.vm.mem_read(c.page, 4096), 'page modifiée après retrait')

    def launch(self):
        # Les SMC du moniteur précèdent la fin du calcul. Rejoindre les fils
        # uniquement lors du bilan final de la sonde.
        if self.elapsed:
            super().launch()

    def interrupt(self, vm, pc, size, data):
        require(self.stall and self.inject.is_set() and not self.ipis and
                self.request == (HALT, self.stage.affinities[self.target], 0, 0), 'mauvaise cible')
        self.ipis.append(send_ipi(vm))

    def observe(self, vm, pc, size, data):
        if pc == RETURN and self.path and self.request[0] == HALT:
            require(self.path == list(ROUTE[:-2]) and self.ipis == [p.SLOTS[self.target]] and
                    vm.cpr_read(3, 4, 4, 0, 1) == self.site+4 and not u64(vm, self.ctx),
                    'échec du SMC privé')
            c = self.cores[self.target]
            require(recovery.gate(vm, c.slot) == REQUESTED and not u64(vm, OBSERVED) and
                    u64(vm, c.page+192) == u64(vm, c.page+176) > 0 and
                    u64(vm, c.page+136) > self.initial, 'demande sans panne')
            check_lock(vm, False, self.full)
            self.calls.append((*self.request, 0))
            self.path.clear()
            self.ipi.set()
            return
        super().observe(vm, pc, size, data)

    def check_return(self, vm):
        if not self.ipi.is_set() or self.elapsed:
            return super().check_return(vm)
        # Une seule lecture du masque. La cible peut se retirer pendant le SMC.
        mask = u64(vm, IN_GUEST)
        require(mask in (self.full, self.full ^ self.bit), 'masque pendant le retrait')
        require(struct.unpack('<qi', vm.mem_read(BHL, 12)) == UNLOCKED, 'verrou hyperviseur')

    def verify_active(self):
        vm, primary = self.vm, self.pages[0]
        c = self.cores[self.target]
        require(c.armed and self.samples >= 7, 'injection absente')
        who, delay, ack = struct.unpack('<3Q', vm.mem_read(primary+200, 24))
        require([i for i, core in self.cores.items() if core.counter.recovered] ==
                ([] if self.stall else [self.target]), 'perte sur une autre cible')
        worst = max(core.counter.max_gap for i, core in self.cores.items()
                    if not self.stall or i != self.target)
        require(0 < worst < 1, 'écart excessif entre FIQ des secondaires sains')
        print(f'Écart maximal entre FIQ des secondaires sains {worst:.3f} s')
        if not self.stall:
            super().verify_active()
            require(not (who or delay or ack or self.ipis) and
                    0 < c.counter.recovered < c.counter.last and c.counter.total > c.before+1,
                    'perte non récupérée')
            print(f'CPU {self.target}, signal perdu puis réémis, 12 CPU actifs')
            return
        hz = self.clock.hz
        require(who == self.target and 2*hz <= delay < 3*hz, 'délai ou cible')
        if self.expect_timeout:
            self.launch()
            for cpu, core in self.cores.items():
                state = REQUESTED if cpu == self.target else COMMITTED
                require(recovery.gate(vm, core.slot) == state and
                        vm.mem_read(STARTED+core.slot, 1) == bytes([1]), 'retrait sans IPI')
            require(not (ack or self.after or self.parked.is_set()) and
                    not u64(vm, OBSERVED) and not any(vm.mem_read(ACTIVE, 4)) and
                    self.mask == self.full and c.counter.total == u64(vm, c.page+192) and
                    self.tx.count(b'OB_MU_TIMER_UNCONFIRMED') == 1 and
                    b'OB_MU_TIMER_RETIRED' not in self.tx, 'faux retrait')
        else:
            require(0 < ack < 2*hz and self.after >= 3 and
                    c.snapshot == vm.mem_read(c.page, 4096), 'progression après retrait')
        expected = [(p.ON64, aff, self.cores[i].page, self.cores[i].page, 0)
                    for aff, i in self.targets.items()]
        expected += [(p.INFO64, aff, 0, 0, 2) for aff in self.targets]
        aff = self.stage.affinities[self.target]
        expected.append((HALT, aff, 0, 0, 0))
        polls = len(self.calls)-17-len(expected)-(0 if self.expect_timeout else 11)
        require(1 <= polls <= 20, 'nombre de consultations')
        if self.expect_timeout:
            expected += [(p.INFO64, aff, 0, 0, 0)] * polls
            require(self.calls[17:] == expected and not self.path and polls >= 15,
                    'retrait annoncé sans retour EL2')
            self.stage.final_mask = self.full
            print(f'CPU {who}, IPI retenue, {polls} réponses ON, retrait non confirmé')
            return
        expected += [(p.INFO64, aff, 0, 0, int(i == polls-1)) for i in range(polls)]
        expected += [(p.INFO64, a, 0, 0, int(i == self.target)) for a, i in self.targets.items()]
        require(self.calls[17:] == expected and not self.path and
                self.tx.count(b'OB_MU_TIMER_RETIRED') == 1 and b'OB_MU_ELEVEN_OK' not in self.tx,
                'états PSCI ou bilan EFI')
        for cpu, core in self.cores.items():
            off = cpu == self.target
            require(recovery.gate(vm, core.slot) == (HALTED if off else COMMITTED) and
                    vm.mem_read(STARTED+core.slot, 1) == bytes([not off]) and
                    u64(vm, core.page+16) == core.page, 'état secondaire')
        require(u64(vm, OBSERVED) == self.bit and not any(vm.mem_read(ACTIVE, 4)) and
                self.mask == self.full ^ self.bit, 'retrait global')
        check_lock(vm, False, self.mask)
        self.stage.retired = self.target
        self.stage.final_mask = self.mask
        print(f'CPU {who}, détection {delay/hz:.4f} s, OFF après {ack/hz:.4f} s, '
              f'{polls} consultations, {self.after} mesures après OFF')


if __name__ == '__main__':
    mode, cpu, duration = sys.argv.pop(1), int(sys.argv.pop(1)), int(sys.argv.pop(1))
    require(mode in ('loss', 'stall', 'withhold') and 1 <= cpu <= 11 and 8 <= duration <= 600,
            'loss|stall|withhold CPU 1–11 durée 8–600 s')
    signal.alarm(duration+75)
    main(stage2=Platform, probe_args=('--timer-watch',), shared=Shared(), startup=COMMANDS,
         console_factory=lambda *args: Watch(*args, duration, cpu, mode))
    signal.alarm(0)
