"""Charge AArch64 sur douze moteurs partageant la RAM de Mu et m1n1."""
import os
import struct
import sys
import threading
import time

from test_mu_active import ActiveCore, Eleven
from test_mu_halt import Halt
from test_mu_parallel import Shared
from mu_boot import require, uni
from mu_console import FAIL, PC, PS
from mu_handoff import main
from mu_sync import u64


class Worker(ActiveCore):
    def compute(self, client):
        vm = self.vm
        try:
            vm.emu_start(vm.reg_read(PC), 0, count=2000000)
        except uni.UcError as error:
            raise RuntimeError(f"CPU {self.cpu} PC relatif {vm.reg_read(PC)-self.page:x}") from error

    def start_active(self, client):
        thread = super().start_active(client)
        vm = self.vm
        vm.hook_add(uni.UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(),
                    begin=self.page+8, end=self.page+8)
        vm.ctl_flush_tb()
        while vm.reg_read(PC) != self.page+8:
            if client.abort.is_set():
                return thread
            self.assertLess(time.monotonic(), client.deadline)
            self.compute(client)
            if client.rest:
                client.abort.wait(client.rest)
            self.assertEqual(vm.reg_read(PS) & 31, 5)
        self.assertEqual(vm.mem_read(self.page+8, 4), struct.pack('<I', 0xd503205f))
        return thread


class Stalled(ValueError):
    def __init__(self, elapsed, previous, current):
        self.stuck = [i for i, (a, b) in enumerate(zip(previous, current)) if b <= a]
        self.elapsed = elapsed
        super().__init__(f'CPU sans progression à {elapsed:.2f} s {self.stuck}')


class Load(Eleven):
    core_type = Worker

    def __init__(self, stage, ref, image, seconds):
        super().__init__(stage, ref, image, 'normal')
        self.seconds = seconds
        # Espacer les tranches des onze fils pour les répétitions sur portable.
        self.rest = int(os.environ.get('OB_LOAD_REST_MS', '250')) / 1000
        require(0 <= self.rest <= 0.5, 'OB_LOAD_REST_MS hors plage 0–500')
        self.pages = []
        self.samples = 0
        self.elapsed = 0
        self.started = None
        self.max_gap = 0
        self.abort = threading.Event()

    def pulse(self, vm, access, addr, size, value, data):
        if value == 1:
            pages = [c.page for c in self.cores.values()]
            primary = u64(vm, pages[0]+168)
            require(primary and not primary % 4096 and primary not in pages and
                    u64(vm, primary+152) == 1, 'page CPU 0')
            self.pages = [primary, *pages]
            self.deadline = time.monotonic()+self.seconds+15
        super().pulse(vm, access, addr, size, value, data)

    def advance(self):
        if not self.pages or self.elapsed:
            return super().advance()
        # Laisser le primaire calculer, sans interrompre les onze autres moteurs.
        vm = self.vm
        vm.emu_start(vm.reg_read(PC), 0, count=1000000)
        self.sample_load()

    def sample_load(self):
        vm = self.vm
        for cpu, job in enumerate(self.jobs, 1):
            if job.done():
                job.result()
                if not self.participating(cpu):
                    continue
                raise ValueError('fin de calcul avant le signal du banc')
        now = time.monotonic()
        require(now < self.deadline, 'délai de charge dépassé')
        if self.started is not None and now < self.last+1:
            return
        current = [u64(vm, page+136) for page in self.pages]
        if self.started is None:
            if min(current) == 0:
                return
            self.started = now
        else:
            if any(new <= old and self.participating(cpu)
                   for cpu, (new, old) in enumerate(zip(current, self.previous))):
                raise Stalled(now-self.started, self.previous, current)
            self.samples += 1
            self.max_gap = max(self.max_gap, now-self.last)
            if self.samples % 30 == 0:
                print(f'{now-self.started:.2f} s, progression des CPU actifs vérifiée', flush=True)
        self.check_sample(current)
        self.last, self.previous = now, current
        if now-self.started >= self.seconds:
            self.elapsed = now-self.started
            for cpu, page in enumerate(self.pages):
                if not self.participating(cpu):
                    continue
                vm.mem_write(page+144, struct.pack('<Q', 1))

    def check_sample(self, current):
        require(self.vm.reg_read(PS) & 31 == 5, 'primaire hors EL1h')

    def wait(self, condition, message, limit=200):
        # Seule la boucle de calcul peut dépasser le budget ordinaire du shell.
        try:
            self.wait_load(condition, message, limit)
        except BaseException:
            self.abort.set()
            raise

    def wait_load(self, condition, message, remaining):
        while remaining:
            require(FAIL not in self.tx, 'sonde ACPI en échec')
            if condition() and self.sent == self.eoi:
                return
            if not self.pages or self.elapsed:
                remaining -= 1
            self.advance()
        raise ValueError(message)

    def run(self, entry):
        super().run(entry)
        require(self.elapsed >= self.seconds and self.samples > 0, 'durée incomplète')
        rounds = []
        for i, page in enumerate(self.pages):
            if not self.participating(i):
                rounds.append(None)
                continue
            value, count, stop, primary, n = struct.unpack('<5Q', self.vm.mem_read(page+128, 40))
            require(count >= self.previous[i] and n == 4096*count and stop == 1 and
                    primary == (i == 0) and value == (page+n*(n+1)//2) % (1 << 64),
                    f'calcul erroné CPU {i}')
            rounds.append(count)
        print(f'Charge EL1h {self.elapsed:.2f} s, {self.samples} intervalles, '
              f'intervalle maximal {self.max_gap:.2f} s, lots de 4096 par CPU 0–11 {rounds}, total {sum(filter(None, rounds))*4096} itérations')


if __name__ == '__main__':
    seconds = int(sys.argv.pop(1))
    if not 1 <= seconds <= 3600:
        raise SystemExit('Durée attendue entre 1 et 3600 secondes')
    main(stage2=Halt, probe_args=('--load',), shared=Shared(),
         console_factory=lambda *args: Load(*args, seconds))
