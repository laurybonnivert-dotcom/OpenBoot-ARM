"""Pannes de minuteurs en charge, retraits simultanés et retour tardif en EL2."""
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
from mu_layout import TIMER_PARK, site
from mu_retry import RETURN
from mu_start import STARTED, X0
from mu_stop import ACTIVE, OBSERVED
from mu_sync import BHL, IN_GUEST, UNLOCKED, check_lock, u64

PARK = HOST+site(0x18e5c)
PARKING = 14
REMOVE_GUEST = 0x1168 if TIMER_PARK else 0x1160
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

    def retire(self):
        vm = self.vm
        # Comme à l'admission, TCG sans CF_PARALLEL décompose les opérations
        # atomiques. Sérialiser uniquement les deux LDCLRAL et le LDSETAL.
        operations = ((REMOVE_GUEST, 0xf8e91169, IN_GUEST, 11, 9),
                      (0x18e30, 0xf8e81128, IN_GUEST, 9, 8),
                      (0x18e78, 0xf8e83128, OBSERVED, 9, 8))
        timer.base.LINE(vm._uch, 1)
        try:
            for offset, word, address, base, bit in operations:
                pc = HOST+offset
                self.until(vm.reg_read(PC), pc)
                require(vm.mem_read(pc, 4) == struct.pack('<I', word) and
                        vm.reg_read(X0+base) == address and vm.reg_read(X0+bit) == 1 << self.slot,
                        'opération atomique de retrait inconnue')
                if TIMER_PARK and offset == REMOVE_GUEST:
                    require(vm.cpr_read(*timer.CTL) == 0 and
                            recovery.gate(vm, self.slot) == PARKING, 'CNTP actif avant le retrait')
                with vm.shared_ram.mask_lock:
                    self.until(pc, pc+4)
            self.until(vm.reg_read(PC), PARK)
        finally:
            timer.base.LINE(vm._uch, 0)

    def freeze(self, client):
        # Le moteur ne reçoit ni temps d'exécution ni entrée EL2 pendant le gel.
        vm = self.vm
        require(vm.reg_read(PS) & 31 == 5 and self.counter.phase == 0 and
                self.page+32 <= vm.reg_read(PC) < self.page+128 and
                vm.cpr_read(*timer.CTL) == 1, 'gel hors calcul')
        self.frozen_page = bytes(vm.mem_read(self.page, 4096))
        self.frozen_pc = vm.reg_read(PC)
        client.frozen.set()
        while not client.ipi[self.cpu].wait(0.02):
            if client.abort.is_set() or client.elapsed:
                return False
            require(time.monotonic() < client.deadline, 'gel non borné')
        require(self.frozen_pc == vm.reg_read(PC) and
                self.frozen_page == vm.mem_read(self.page, 4096), 'activité pendant le gel')
        return True

    def advance_timer(self, client):
        vm = self.vm
        target = self.cpu in client.faults
        if target and client.enable[self.cpu].is_set() and not self.armed:
            self.armed = True
            self.before = self.counter.total
            require(self.before >= 2, 'panne avant les interruptions périodiques')
            if self.cpu == client.blocked:
                if not self.freeze(client):
                    return False
            elif client.stall:
                vm.mem_write(self.page+184, struct.pack('<Q', 1))
            else:
                require(not LOSS(vm._uch, 1), 'signal déjà perdu')
        # Seul le fil de la cible commande sa ligne. La première entrée EL2
        # doit traiter la demande sans écrire PC, SPSR ou ELR depuis le banc.
        if target and client.ipi[self.cpu].is_set():
            self.retire()
            self.counter.verify(vm)
            expected_ctl = 5 if self.cpu == client.blocked else 7
            require(vm.reg_read(PC) == PARK and vm.reg_read(PS) & 0x3cf == 0x3c9 and
                    recovery.gate(vm, self.slot) == HALTED and
                    vm.cpr_read(*timer.CTL) == (0 if TIMER_PARK else expected_ctl) and
                    self.counter.total == u64(vm, self.page+176) and
                    u64(vm, OBSERVED) & (1 << self.slot), 'retrait EL2 incomplet')
            self.snapshot = bytes(vm.mem_read(self.page, 4096))
            client.parked[self.cpu].set()
            return False
        super().advance_timer(client)
        require(vm.reg_read(PC) != PARK, 'retrait spontané')
        return True


class Watch(TimedLoad):
    core_type = WatchedCore
    primary_counter = WatchedCounter

    def __init__(self, stage, ref, image, seconds, faults, mode):
        super().__init__(stage, ref, image, seconds)
        self.faults = set(faults)
        self.stall = mode != 'loss'
        self.expect_timeout = mode in ('withhold', 'freeze')
        self.late = mode in ('late', 'thaw', 'overlap')
        self.blocked = faults[0] if mode in ('freeze', 'thaw', 'overlap') else None
        self.delayed = self.blocked or (faults[-1] if mode in ('late', 'withhold') else None)
        self.overlap = mode == 'overlap'
        self.waves = [set(faults)]
        if mode == 'sequence':
            self.waves = [{i} for i in faults]
        elif self.overlap:
            self.waves = [{self.blocked}, self.faults - {self.blocked}]
        self.wave = -1
        self.enable = {i: threading.Event() for i in faults}
        self.frozen = threading.Event()
        self.retiring = self.faults.copy() if self.stall else set()
        if self.expect_timeout:
            self.retiring.remove(self.delayed)
        self.initial = {}
        self.ipi = {i: threading.Event() for i in faults}
        self.parked = {i: threading.Event() for i in faults}
        self.after = 0
        self.ipis, self.polled = set(), set()
        self.full = sum(1 << slot for slot in p.SLOTS)
        self.bits = sum(1 << p.SLOTS[i] for i in self.retiring)
        self.expiry_samples = 0
        hook(self.vm, self.interrupt, IPI)
        hook(self.vm, reject_global, *GLOBAL)

    def report(self, cpu):
        # TIMER_REPORT dans la page du primaire, indexé par CPU invité.
        return struct.unpack('<4Q', self.vm.mem_read(self.pages[0]+3072+32*(cpu-1), 32))

    def expect_tick(self, cpu):
        return not (cpu in self.initial and self.stall and
                    (self.is_frozen(cpu) or u64(self.vm, self.pages[cpu]+192)))

    def is_frozen(self, cpu):
        return cpu == self.blocked and self.frozen.is_set()

    def in_guest(self, cpu):
        return cpu not in self.parked or not self.parked[cpu].is_set()

    def participating(self, cpu):
        return self.in_guest(cpu) and not self.is_frozen(cpu)

    def arm_wave(self, current, confirmed):
        self.wave += 1
        self.prior_mask = sum(1 << p.SLOTS[i] for i in confirmed)
        for i in self.waves[self.wave]:
            self.initial[i] = current[i]
            self.enable[i].set()
        print(f'Intervalle {self.samples}, panne {sorted(self.waves[self.wave])}, '
              f'déjà OFF {sorted(confirmed)}')

    def check_sample(self, current):
        super().check_sample(current)
        if self.samples == 2:
            self.arm_wave(current, set())
        if self.wave < 0 or not self.stall:
            return

        vm = self.vm
        require(not any(vm.mem_read(ACTIVE, 4)), 'quarantaine globale')
        confirmed = set()
        for i in self.faults:
            core = self.cores[i]
            _, expired, ack, _ = self.report(i)
            if self.is_frozen(i):
                require(core.frozen_page == vm.mem_read(core.page, 4096), 'page gelée modifiée')
            if ack:
                require(i in self.retiring and self.parked[i].is_set(), 'faux retrait')
                confirmed.add(i)
            if self.parked[i].is_set():
                require(core.snapshot == vm.mem_read(core.page, 4096), 'page réutilisée')
            if i == self.delayed and expired and not self.ipi[i].is_set():
                require(not ack and expired >= 2*self.clock.hz and
                        recovery.gate(vm, core.slot) == REQUESTED and
                        u64(vm, IN_GUEST) & (1 << core.slot) and
                        not u64(vm, OBSERVED) & (1 << core.slot), 'expiration sans cible active')
                self.expiry_samples += 1
        if self.wave+1 < len(self.waves):
            ready = self.expiry_samples > 0 if self.overlap else self.waves[self.wave] <= confirmed
            if ready:
                self.arm_wave(current, confirmed)
        if (self.late and self.expiry_samples >= 2 and not self.ipi[self.delayed].is_set()
                and confirmed == self.retiring - {self.delayed}):
            # Laisser passer un intervalle complet après expiration. Les autres
            # retraits doivent être terminés avant la livraison tardive.
            self.ipi[self.delayed].set()
        if confirmed == self.retiring and (not self.expect_timeout or self.expiry_samples):
            require(u64(vm, IN_GUEST) == self.full ^ self.bits, 'masque après retrait')
            self.after += 1

    def launch(self):
        # Les SMC du moniteur précèdent la fin du calcul.
        if self.elapsed:
            super().launch()

    def interrupt(self, vm, pc, size, data):
        cpu = self.targets[self.request[1]]
        require(self.stall and cpu in self.initial and
                cpu not in self.ipis and self.request == (HALT, self.stage.affinities[cpu], 0, 0),
                'mauvaise cible ou nouvelle demande')
        require(send_ipi(vm) == p.SLOTS[cpu], 'mauvais emplacement pour l’IPI')
        self.ipis.add(cpu)

    def observe(self, vm, pc, size, data):
        if pc == RETURN and self.path and self.request[0] == HALT:
            i = self.targets[self.request[1]]
            require(self.path == list(ROUTE[:-2]) and i in self.ipis and
                    vm.cpr_read(3, 4, 4, 0, 1) == self.site+4 and not u64(vm, self.ctx),
                    'échec du SMC privé')
            c = self.cores[i]
            require(recovery.gate(vm, c.slot) == REQUESTED and
                    u64(vm, OBSERVED) == self.prior_mask, 'retrait avant demande')
            if i == self.blocked:
                require(self.is_frozen(i) and c.frozen_page == vm.mem_read(c.page, 4096)
                        and not u64(vm, c.page+192), 'gel incomplet')
            else:
                require(u64(vm, c.page+192) == u64(vm, c.page+176) > 0 and
                        u64(vm, c.page+136) > self.initial[i], 'demande sans panne')
            check_lock(vm, False, self.full ^ self.prior_mask)
            self.calls.append((*self.request, 0))
            self.path.clear()
            return
        super().observe(vm, pc, size, data)

    def check_return(self, vm):
        if not self.ipis or self.elapsed:
            return super().check_return(vm)
        mask = u64(vm, IN_GUEST)
        require(mask & ~self.bits == self.full ^ self.bits, 'masque pendant le retrait')
        require(struct.unpack('<qi', vm.mem_read(BHL, 12)) == UNLOCKED, 'verrou hyperviseur')
        cpu = self.targets[self.request[1]]
        require(self.request[0] == p.INFO64 and cpu in self.ipis, 'consultation sans demande')
        if cpu not in self.polled:
            require(self.calls[-1][-1] == 0, 'OFF sans livraison')
            self.polled.add(cpu)
            group = self.waves[self.wave]
            if group <= self.polled:
                require(all(recovery.gate(vm, p.SLOTS[i]) == REQUESTED for i in group)
                        and mask == self.full ^ self.prior_mask, 'demandes non simultanées')
                for i in group - {self.delayed}:
                    self.ipi[i].set()

    def verify_calls(self):
        expected = [(p.ON64, aff, self.cores[i].page, self.cores[i].page, 0)
                    for aff, i in self.targets.items()]
        expected += [(p.INFO64, aff, 0, 0, 2) for aff in self.targets]
        calls = self.calls[17:]
        require(calls[:22] == expected and not self.path and self.polled == self.faults,
                'admission ou chevauchement incomplet')
        calls = calls[22:]
        if not self.expect_timeout:
            require(calls[-11:] == [(p.INFO64, a, 0, 0, int(i in self.retiring))
                                    for a, i in self.targets.items()], 'bilan PSCI')
            calls = calls[:-11]
        polls = {i: [] for i in self.faults}
        requested = set()
        for op, affinity, x2, x3, state in calls:
            i = self.targets[affinity]
            require(i in self.faults and x2 == x3 == 0, 'SMC inattendu')
            if op == HALT:
                require(i not in requested and state == 0, 'arrêt répété ou refusé')
                requested.add(i)
            else:
                require(op == p.INFO64 and i in requested, 'ordre de surveillance')
                polls[i].append(state)
        for i in sorted(self.faults):
            hz = self.clock.hz
            delay, expired, ack, blocked = self.report(i)
            require((2*hz <= blocked < 3*hz) if i == self.blocked else blocked == 0,
                    'mauvaise classification du gel')
            states = polls[i]
            require(2*hz <= delay < 3*hz and len(states) >= 2 and
                    states == [0]*(len(states)-1)+[int(i in self.retiring)], 'états de retrait')
            if i == self.delayed:
                require(2*hz <= expired < 3*hz and self.expiry_samples >= (2 if self.late else 1) and
                        (ack > expired+hz if self.late else ack == 0), 'retour tardif incorrect')
            else:
                require(not expired and 0 < ack < 2*hz, 'expiration inattendue')
            timeout = f', expiration {expired/hz:.4f} s' if expired else ''
            status = f'OFF {ack/hz:.4f} s' if ack else 'toujours ON'
            print(f'CPU {i}, détection {delay/hz:.4f} s{timeout}, '
                  f'{status}, {len(states)} consultations')

    def verify_active(self):
        vm = self.vm
        require({i for i, c in self.cores.items() if c.armed} == self.faults and
                self.samples >= 7, 'injection absente')
        require({i for i, c in self.cores.items() if c.counter.recovered} ==
                (set() if self.stall else self.faults), 'perte sur une autre cible')
        healthy = {i for i in self.cores if not self.stall or i not in self.faults}
        require(all(self.report(i) == (0, 0, 0, 0) for i in healthy), 'faux diagnostic')
        gaps = [self.counter.max_gap, *(self.cores[i].counter.max_gap for i in healthy)]
        require(all(0 < gap < 1 for gap in gaps), 'écart excessif entre FIQ des CPU sains')
        print(f'CPU sains {len(gaps)}, écart maximal entre FIQ {max(gaps):.3f} s')
        if not self.stall:
            super().verify_active()
            for i in self.faults:
                c = self.cores[i]
                require(not self.ipis and 0 < c.counter.recovered < c.counter.last and
                        c.counter.total > c.before+1, 'perte non récupérée')
            print('Signal perdu puis réémis, 12 CPU actifs')
            return
        if self.expect_timeout:
            self.launch()
        self.verify_calls()
        marker = b'UNCONFIRMED' if self.expect_timeout else b'LATE' if self.late else b'RETIRED'
        require(self.tx.count(b'OB_MU_TIMER_') == self.tx.count(b'OB_MU_TIMER_'+marker) == 1
                and b'OB_MU_ELEVEN_OK' not in self.tx and self.after >= (1 if self.expect_timeout else 3),
                'bilan EFI incomplet')
        for i, c in self.cores.items():
            off = i in self.retiring
            gate = HALTED if off else REQUESTED if i in self.faults else COMMITTED
            require(recovery.gate(vm, c.slot) == gate and
                    vm.mem_read(STARTED+c.slot, 1) == bytes([not off]) and
                    u64(vm, c.page+16) == c.page, 'état secondaire')
            require(not u64(vm, c.page+216), 'fausse alerte sur le primaire')
            if i == self.blocked:
                require(self.frozen.is_set() and c.counter.total == c.before and
                        c.frozen_page == vm.mem_read(c.page, 4096), 'reprise EL1 après gel')
            elif i in self.faults:
                require(c.counter.total == u64(vm, c.page+192), 'nouvel EOIR après panne')
            if off:
                require(c.snapshot == vm.mem_read(c.page, 4096), 'page modifiée après retrait')
        require(u64(vm, OBSERVED) == self.bits and not any(vm.mem_read(ACTIVE, 4)) and
                self.mask == self.full ^ self.bits, 'retrait global')
        check_lock(vm, False, self.mask)
        self.stage.retired = frozenset(self.retiring)
        self.stage.final_mask = self.mask
        print(marker.decode(), sorted(self.retiring), self.after, 'mesures après bilan')


if __name__ == '__main__':
    mode = sys.argv.pop(1)
    cpus = [int(x) for x in sys.argv.pop(1).split(',')]
    duration = int(sys.argv.pop(1))
    minimum = {'late': 12, 'thaw': 12, 'overlap': 16, 'sequence': 6+4*len(cpus)}.get(mode, 8)
    require(mode not in ('freeze', 'thaw') or len(cpus) == 1, 'une cible de gel')
    require(mode not in ('sequence', 'overlap') or len(cpus) >= 2, 'deux cibles minimum')
    require(mode in ('loss', 'stall', 'withhold', 'late', 'sequence', 'freeze', 'thaw', 'overlap') and
            1 <= len(cpus) == len(set(cpus)) <= 11 and all(1 <= i <= 11 for i in cpus)
            and minimum <= duration <= 600,
            f'loss|stall|withhold|late|sequence|freeze|thaw|overlap CPU distincts 1–11 séparés par des virgules, '
            f'durée {minimum}–600 s')
    signal.alarm(duration+75)
    main(stage2=Platform, probe_args=('--timer-watch',), shared=Shared(), startup=COMMANDS,
         console_factory=lambda *args: Watch(*args, duration, cpus, mode))
    signal.alarm(0)
