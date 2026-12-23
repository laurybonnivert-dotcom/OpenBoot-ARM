"""Interrompre la sonde en plein calcul puis reprendre chaque absent via le vecteur FIQ."""
from dataclasses import replace
import sys
import threading

sys.path.insert(0, 'scripts')
from mu_layout import use_rendezvous
use_rendezvous(mixed=True)

import smp_recovery as r
import test_rv_quarantine as q
from mu_isolate import Rendezvous, enter
from parallel_profile import Inflight
from test_mu_halt import COMMITTED, IPI, REQUESTED
from test_mu_load import Load, Shared, Stalled, Worker
from test_mu_parallel import hook
from mu_boot import require
from mu_console import PC, PS
from mu_handoff import HOST, main
from mu_init import CORE_DATA
from mu_retry import VECTOR
from mu_sync import check_lock, u64


class Mixed(Inflight):
    trace_prefix = 'mu-mixed.'
    profile = replace(Inflight.profile, manifest='audit/t6040-mixed.sha256',
                      begin=0x8fb48, end=0x950b0)


class Held(Worker):
    def compute(self, client):
        if self.cpu in client.missing and client.freeze.is_set():
            client.held[self.cpu].set()
            require(client.abort.wait(8), 'absence non détectée')
            return
        super().compute(client)


class Fault(Rendezvous, Load):
    core_type = Held
    send, log = 0x5a78c, 0x604a4

    def __init__(self, stage, ref, image, seconds):
        # Deux intervalles supplémentaires peuvent être nécessaires après la suspension.
        super().__init__(stage, ref, image, seconds+10)
        self.duration = seconds
        self.configure((9, 10, 11), (9, 11))
        self.freeze = threading.Event()
        self.held = {i: threading.Event() for i in self.missing}

    def advance(self):
        super().advance()
        if self.samples and not self.freeze.is_set() and self.last-self.started >= self.duration:
            self.freeze.set()
            require(all(e.wait(3) for e in self.held.values()), 'suspension incomplète')
            # Le dernier lot en cours a pu finir entre la mesure et la suspension.
            self.previous = [u64(self.vm, page+136) for page in self.pages]

    def run(self, entry):
        try:
            super().run(entry)
        except Stalled as error:
            require(self.freeze.is_set() and tuple(error.stuck) == self.missing,
                    f'blocage inattendu {error.stuck}')
            require(len({job.result() for job in self.jobs}) == 11, 'lot incomplet')
            self.mask = 1 | sum(1 << c.slot for c in self.cores.values())
            check_lock(self.vm, False, self.mask)
            require(all(u64(self.vm, page+144) == 0 for page in self.pages), 'arrêt déjà demandé')
            require(all(r.gate(self.vm, c.slot) == COMMITTED for c in self.cores.values()),
                    'retrait avant le diagnostic')
            self.stage.final_mask = self.mask
            self.stage.expected_parked = 0
            self.stalled_in_guest = True
            print(f'{self.last-self.started:.2f} s sur 12 CPU, {self.samples} intervalles, '
                  f'CPU {error.stuck} figés à {error.elapsed:.2f} s, neuf compteurs en progression')
        else:
            raise RuntimeError('blocage attendu absent')

    def recover(self):
        vm = self.vm
        hook(vm, self.interrupt, IPI)
        vm.ctl_flush_tb()

        def snapshot():
            pages = [bytes(vm.mem_read(page, 4096)) for page in self.pages]
            contexts = [bytes(vm.mem_read(r.LAUNCH+40*c.slot, 40)) for c in self.cores.values()]
            return pages, contexts

        initial = snapshot()
        self.isolate()
        remaining = self.absent
        for i in (10, 11, 9):
            c = self.cores[i]
            engine = c.vm
            engine.cpr_write(3, 4, 4, 0, 0, engine.reg_read(PS))
            engine.cpr_write(3, 4, 4, 0, 1, engine.reg_read(PC))
            enter(engine, c.slot)
            c.until(VECTOR+0x500, HOST+q.PARK)
            remaining &= ~(1 << c.slot)
            check_lock(vm, False, remaining)
            require(u64(vm, q.MISSING) == self.absent and
                    u64(vm, q.OBSERVED) == self.mask & ~remaining, 'masques après retour')
            require(snapshot() == initial, 'réutilisation d’une page ou du contexte')
            for j in self.missing:
                slot = self.cores[j].slot
                state = REQUESTED if j in self.requested else COMMITTED
                require(r.gate(vm, slot) == state and vm.mem_read(q.STARTED+slot, 1) == b'\1'
                        and vm.mem_read(CORE_DATA+32*j, 4) == bytes(4), 'faux retrait')
            print(f'FIQ du CPU {i}, {remaining.bit_count()} absent(s)')
        self.stage.check_text()
        require(not remaining, 'quarantaine incomplète')


if __name__ == '__main__':
    duration = int(sys.argv.pop(1))
    require(1 <= duration <= 3600, 'durée entre 1 et 3600 secondes')
    console = main(stage2=Mixed, probe_args=('--load',), shared=Shared(),
                   console_factory=lambda *args: Fault(*args, duration))
    console.recover()
