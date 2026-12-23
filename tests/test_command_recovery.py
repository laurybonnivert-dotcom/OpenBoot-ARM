"""Injecter une panne dans la commande sum lancée sur la console de Mu."""
import signal
import struct
import sys
import threading
import time

from test_shell_failover import Backup, Failover, FailoverPlatform, Memory
from test_psci_timer import TimedLoad, timer, run_bounded
from mu_boot import arm, require
from mu_console import COMMAND, PC, PROMPT, PS
from mu_handoff import main
from mu_layout import TIMER_PARK
from mu_sync import u64

BATCHES = 256
SIZE = 65536
BEGIN = b'OB_SUM_BEGIN'
END = b'OB_SUM_END'


def total(n):
    return n*(n+1)//2


class Candidate(Backup):
    def advance_timer(self, client):
        if self.cpu != 1:
            return super().advance_timer(client)
        # L’injection commune aux CPU 0 et 1 se fait entre deux tranches
        # du CPU 1. Le verrou du banc ne concerne aucun autre moteur.
        with client.injection:
            if not client.stop_one.is_set() or client.stopped.is_set():
                return super().advance_timer(client)
            vm = self.vm
            pc = vm.reg_read(PC)
            require(self.page+32 <= pc < self.page+128 and vm.reg_read(PS) & 31 == 5
                    and self.counter.phase == 0, 'CPU 1 hors calcul')
            ticks = self.counter.total
            require(client.snapshot_one == vm.mem_read(self.page, 4096), 'injection décalée')
            client.stopped.set()
            if client.scenario == 'timer':
                vm.mem_write(self.page+184, struct.pack('<Q', 1))
                return super().advance_timer(client)
        while not client.wake.wait(0.02):
            if client.abort.is_set():
                return False
            require(time.monotonic() < client.deadline, 'gel secondaire non borné')
            if client.elapsed:
                break
        require(vm.reg_read(PC) == pc and client.snapshot_one == vm.mem_read(self.page, 4096)
                and self.counter.total == ticks, 'activité du CPU 1 figé')
        if not client.wake.is_set():
            return False
        require(u64(vm, client.pages[0]+144) == 3, 'réveil avant relève')
        return super().advance_timer(client)

    def run_slice(self, client):
        if u64(self.vm, client.pages[0]+144) == self.cpu+1:
            # Appliquer le budget continu du primaire une fois la décision publiée.
            run_bounded(self.vm, self.vm.reg_read(PC), 12)
            require(client.shell.is_set(), 'arrêt prématuré du nouveau primaire')
        else:
            super().run_slice(client)


class SumCommand(Failover):
    candidates = (1, 2)
    core_type = Candidate
    prefix = COMMAND+f' sum {BATCHES}\r'.encode()
    after_command = b'echo OB_CPU2_SEUL\r'
    freeze_offset = 128
    loop_offset = 1024
    loop_size = 192

    def __init__(self, *args):
        super().__init__(*args)
        self.owner = {'normal': 0, 'single': 1, 'dual': 2, 'late': 2, 'timer': 2}[self.scenario]
        self.stage.owner = self.owner
        self.worker_first = self.owner+1
        self.injection = threading.Lock()
        self.stop_one = threading.Event()
        self.stopped = threading.Event()
        self.wake = threading.Event()
        self.issued = False

    def write(self, vm, access, addr, size, value, data):
        if not self.issued:
            self.tx.append(value & 255)
            require(len(self.tx) < 1024*1024, 'trace initiale trop longue')
            if self.tx.endswith(PROMPT):
                require(vm is self.vm and not self.consumed, 'commande déjà lancée')
                self.issued = True
                vector = vm.reg_read(arm.UC_ARM64_REG_VBAR_EL1)+0x280
                self.counter = self.primary_counter(vm, 0, vector, self.on_tick)
                self.queue(self.prefix)
                timer.TICKS(vm._uch, 128)
            return
        super().write(vm, access, addr, size, value, data)
        if self.tx.endswith(BEGIN):
            require(vm is self.vm and self.consumed == self.prefix, 'lancement hors primaire')
        if self.tx.endswith(PROMPT):
            print('Invite', self.prompts, 'à', round(time.monotonic()-self.start_freeze, 3),
                  's, octets consommés', len(self.consumed))
        if self.tx.endswith(END):
            require(vm.cpr_read(*timer.TPIDR) == self.owner, 'sortie du mauvais CPU')

    def prompt_tick(self, vm, counter):
        before = self.queued
        super().prompt_tick(vm, counter)
        if not before and self.queued:
            print('Envoi à', round(time.monotonic()-self.start_freeze, 3), 's')

    def read(self, vm, *args):
        super().read(vm, *args)
        if self.consumed == self.prefix:
            timer.TICKS(vm._uch, 0)

    def on_tick(self):
        if self.pulses:
            super().on_tick()

    def freeze(self, vm, access, addr, size, value, data):
        if self.samples < 2 or self.triggered:
            return
        page = self.pages[0]
        self.done = u64(vm, page+136)
        n = self.done*SIZE
        require(0 < self.done < BATCHES and u64(vm, page+3072+8*(self.done & 1)) == total(n)
                and value == total(n+SIZE//2), 'gel hors du demi-lot attendu')
        require(self.tx.count(BEGIN) == 1 and END not in self.tx and self.tx.count(PROMPT) == 1,
                'commande inactive')
        # Ne jamais retenir le CPU 0 en attendant une tranche du CPU 1.
        # Choisir un autre demi-lot si le prochain PPI est déjà imminent.
        if not self.injection.acquire(blocking=False):
            return
        try:
            if vm.cpr_read(*timer.CVAL)-vm.cpr_read(3, 3, 14, 0, 1) < self.clock.hz//200:
                return
            if self.owner == 2:
                self.snapshot_one = bytes(vm.mem_read(self.pages[1], 4096))
                self.stopped_at = time.monotonic()
                self.stop_one.set()
            super().freeze(vm, access, addr, size, value, data)
        finally:
            self.injection.release()

    def finish_normal(self, vm, primary):
        # La commande se termine seule lorsque son dernier lot est publié.
        require(u64(vm, primary+240) == BATCHES, 'argument du shell')

    def return_old(self):
        super().return_old()
        self.wake.set()
        # Ne soumettre la deuxième commande qu’après un nouveau lot et un PPI.
        page = self.pages[1]
        work, = struct.unpack_from('<Q', self.snapshot_one, 136)
        ticks, = struct.unpack_from('<Q', self.snapshot_one, 176)
        limit = time.monotonic()+3
        while u64(self.vm, page+136) <= work or u64(self.vm, page+176) <= ticks:
            require(time.monotonic() < limit and not self.abort.wait(0.01), 'CPU 1 sans reprise')

    def participating(self, cpu):
        if cpu == 1 and (self.scenario == 'timer' or self.wake.is_set()):
            return True
        return super().participating(cpu)

    def verify_return(self):
        TimedLoad.verify_return(self)
        done = self.done if self.owner else BATCHES
        result = f'OB_SUM_END CPU{self.owner} {done:04d} {total(BATCHES*SIZE):016d}'.encode()
        require(self.tx.count(BEGIN) == self.tx.count(END) == self.tx.count(result) == 1 and
                self.tx.index(BEGIN) < self.tx.index(result) < self.tx.index(PROMPT, self.tx.index(BEGIN))
                and self.consumed.count(self.prefix) == 1, 'commande rejouée ou somme incorrecte')
        if self.owner == 2:
            require(self.stopped.is_set() and self.stopped_at < self.first and
                    self.first-self.stopped_at >= 1.8, 'pannes sans chevauchement')
            if self.scenario == 'timer':
                page = self.pages[1]
                before, = struct.unpack_from('<Q', self.snapshot_one, 136)
                require(u64(self.vm, page+136) > before and u64(self.vm, page+192) ==
                        u64(self.vm, page+176) > 0, 'minuteur du CPU 1 encore actif')
            else:
                print('Gel simultané avant la première invite', round(self.first-self.stopped_at, 3), 's')
        print('Commande sum, lots validés', done, 'sur', BATCHES, 'résultat', total(BATCHES*SIZE))


if __name__ == '__main__':
    mode = sys.argv.pop(1)
    require(TIMER_PARK and mode in ('normal', 'single', 'dual', 'late', 'timer'),
            'OB_TIMER_PARK=1 normal|single|dual|late|timer')
    signal.alarm(85)
    main(stage2=FailoverPlatform, probe_args=('--command',), shared=Memory(),
         console_factory=lambda *args: SumCommand(*args, 9, mode))
    signal.alarm(0)
