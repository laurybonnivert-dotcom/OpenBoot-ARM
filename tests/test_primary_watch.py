"""Suspendre le moteur du CPU 0 en EL1 sans suspendre les onze secondaires."""
import signal
import struct
import sys
import time

from test_timer_watch import GLOBAL, WatchedCore, WatchedCounter, reject_global
from test_psci_timer import Platform, TimedLoad
from test_mu_active import COMMITTED
from test_mu_parallel import Shared, hook
from test_mu_halt import IPI
import smp_recovery as recovery
import test_mu_psci as p
from mu_boot import COMMANDS, PASS, require, uni
from mu_console import PC, PROMPT, PS
from mu_handoff import main
from mu_start import STARTED
from mu_stop import ACTIVE, OBSERVED
from mu_sync import check_lock, u64


class Primary(TimedLoad):
    core_type = WatchedCore
    faults = ()
    primary_counter = WatchedCounter
    freeze_offset = 136

    def __init__(self, stage, ref, image, seconds, mode):
        super().__init__(stage, ref, image, seconds)
        self.scenario = mode
        self.paused = self.triggered = False
        self.during = self.after = 0
        self.full = sum(1 << slot for slot in p.SLOTS)
        hook(self.vm, reject_global, *GLOBAL, IPI)

    def pulse(self, vm, access, addr, size, value, data):
        super().pulse(vm, access, addr, size, value, data)
        if value == 1:
            addr = self.pages[0]+self.freeze_offset
            vm.hook_add(uni.UC_HOOK_MEM_WRITE, self.freeze, begin=addr, end=addr)

    def freeze(self, vm, access, addr, size, value, data):
        # Suspendre sur la publication d'un lot, jamais au milieu d'un EOIR.
        if self.samples < 2 or self.triggered:
            return
        require(vm.reg_read(PS) & 31 == 5 and size == 8 and self.counter.phase == 0,
                'suspension hors calcul EL1')
        self.triggered = True
        vm.emu_stop()

    def participating(self, cpu):
        return cpu != 0 or not self.paused

    def expect_tick(self, cpu):
        return self.participating(cpu)

    def reports(self):
        return [struct.unpack('<4Q', self.vm.mem_read(page+200, 32))
                for page in self.pages[1:]]

    def check_sample(self, current):
        if self.paused:
            self.check_ticks()
            self.during += 1
            require(self.snapshot == self.vm.mem_read(self.pages[0], 4096) and
                    self.counter.total == self.fixed_ticks and self.vm.reg_read(PC) == self.fixed_pc,
                    'le primaire a avancé pendant le gel')
            require(not any(row[3] for row in self.reports()), 'fausse reprise')
        else:
            super().check_sample(current)
            if self.triggered:
                self.after += 1
        check_lock(self.vm, False, self.full)
        require(not u64(self.vm, OBSERVED) and not any(self.vm.mem_read(ACTIVE, 4)),
                'arrêt global')

    def execute_guest(self, entry):
        super().execute_guest(entry)
        require(self.triggered and not self.elapsed and len(self.calls) == 39 and not self.path,
                'gel primaire manqué')
        vm = self.vm
        self.paused = True
        self.fixed_pc, self.fixed_ticks = vm.reg_read(PC), self.counter.total
        self.snapshot = bytes(vm.mem_read(self.pages[0], 4096))
        require(all(count and not alarm and not resumed
                    for count, _, alarm, resumed in self.reports()), 'surveillance non armée')
        def counters():
            return [(u64(vm, page+136), u64(vm, page+176)) for page in self.pages[1:]]

        before = counters()
        start = time.monotonic()
        # Le banc ne fait que lire les mesures pendant la panne. La détection
        # est effectuée en EL1 par chaque vecteur secondaire, dans sa page.
        hold = {'brief': 0.6, 'resume': 5, 'absent': self.seconds}[self.scenario]
        while not self.elapsed and time.monotonic()-start < hold:
            require(not self.abort.wait(0.01), 'secondaire en erreur')
            self.sample_load()
        frozen = time.monotonic()-start
        deltas = [(lots-old, ticks-prev) for (lots, ticks), (old, prev)
                  in zip(counters(), before)]
        require(all(lots > 0 and ticks > 0 for lots, ticks in deltas),
                'secondaire sans progression pendant la panne')
        print('Pendant le gel, lots de 4096 et PPI par secondaire', deltas,
              'totaux', sum(n for n, _ in deltas)*4096, sum(k for _, k in deltas))
        reports = self.reports()
        alarms = [delay/self.clock.hz for _, _, delay, _ in reports]
        if self.scenario == 'brief':
            require(not any(alarms), 'fausse alerte avant deux secondes')
        else:
            require(self.during >= 4 and all(2 <= t < 3 for t in alarms) and
                    all(row[0] == u64(vm, self.pages[0]+136) for row in reports),
                    f'détection primaire incomplète {alarms}')
        print(f'CPU 0 figé {frozen:.3f} s, {self.during} intervalles, '
              f'{sum(bool(t) for t in alarms)} alertes, délais {min(alarms):.3f}–{max(alarms):.3f} s')
        if self.scenario == 'absent':
            require(self.elapsed and not self.tx.endswith(PROMPT) and self.tx.count(PASS) == 1,
                    'fin sans primaire incohérente')
            self.stalled_in_guest = True
            return
        self.paused = False
        super().execute_guest(self.fixed_pc)

    def verify_return(self):
        if self.scenario != 'absent':
            super().verify_return()

    def verify_active(self):
        vm = self.vm
        reports = self.reports()
        if self.scenario == 'absent':
            self.launch()
            expected = [(p.ON64, aff, self.cores[i].page, self.cores[i].page, 0)
                        for aff, i in self.targets.items()]
            expected += [(p.INFO64, aff, 0, 0, 2) for aff in self.targets]
            require(self.calls[17:] == expected and self.snapshot == vm.mem_read(self.pages[0], 4096)
                    and not any(row[3] for row in reports), 'reprise inattendue')
            self.stage.final_mask = self.full
        else:
            super().verify_active()
            require(self.after >= 3 and self.counter.total > self.fixed_ticks, 'reprise trop courte')
            if self.scenario == 'resume':
                frozen, = struct.unpack_from('<Q', self.snapshot, 136)
                require(all(delay and new > frozen for _, _, delay, new in reports),
                        'reprise non observée par les onze CPU')
            else:
                require(not any(delay or new for _, _, delay, new in reports), 'fausse alerte')
        check_lock(vm, False, self.full)
        for c in self.cores.values():
            require(recovery.gate(vm, c.slot) == COMMITTED and
                    vm.mem_read(STARTED+c.slot, 1) == bytes([1]) and
                    u64(vm, c.page+168) == self.pages[0] and 0 < c.counter.max_gap < 1,
                    'secondaire interrompu')
        print('Onze secondaires actifs, écart FIQ maximal',
              f'{max(c.counter.max_gap for c in self.cores.values()):.3f} s')


if __name__ == '__main__':
    mode, seconds = sys.argv.pop(1), int(sys.argv.pop(1))
    require(mode in ('brief', 'resume', 'absent') and 11 <= seconds <= 600,
            'brief|resume|absent durée 11–600 s')
    signal.alarm(seconds+75)
    main(stage2=Platform, probe_args=('--timer-watch',), shared=Shared(), startup=COMMANDS,
         console_factory=lambda *args: Primary(*args, seconds, mode))
    signal.alarm(0)
