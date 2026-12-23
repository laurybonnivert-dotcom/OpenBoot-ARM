"""Onze secondaires en parallèle. Le CPU 0 exécute la sonde Mu en EL1h."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import struct
import sys
import threading
import time

import test_mu_psci as p
import test_mu_secondary as smp
import smp_recovery as r
from test_mu_parallel import Batch, Clock, Core, Pending, Shared, ENTRY_WAIT
from mu_layout import site
from mu_boot import require, uni
from mu_console import Console, PC, PS
from mu_handoff import HOST, ENTER, ERET, main
from mu_init import CORE_DATA
from mu_retry import RETURN
from mu_start import STARTED, X0
from mu_stop import ACTIVE, OBSERVED
from mu_sync import check_lock, IN_GUEST, u64

FINISH, LDSETAL, PARK = HOST+0xa2c, HOST+site(0x77c30), HOST+0x18e5c
ADMITTED, COMMITTED, ADMISSION_EXPIRED = 3, 11, 12
MARKERS = {'normal': b'OB_MU_ELEVEN_OK', 'race': b'OB_MU_ELEVEN_OK',
           'admitted': b'OB_MU_TEN_ONE_OFF',
           'silent': b'OB_MU_TEN_ONE_SILENT', 'publishing': b'OB_MU_TEN_ONE_PENDING'}


class Active(Pending):
    trace_prefix = 'mu-active.'
    profile = replace(Pending.profile, manifest='audit/t6040-active.sha256')


class ActiveClock(Clock):
    counter_pc = HOST+0xbc8


class ActiveCore(Core):
    def setup_cpu(self, cpu, client, page):
        super().setup_cpu(cpu, client, page)
        if cpu == 1:
            client.progress = page+24
            client.vm.hook_add(uni.UC_HOOK_MEM_WRITE, client.pulse,
                               begin=client.progress, end=client.progress)

    def advancing(self, address):
        # Lecture dans la RAM commune depuis ce moteur, jamais depuis celui du primaire.
        before = u64(self.vm, address)
        limit = time.monotonic()+5
        while time.monotonic() < limit:
            after = u64(self.vm, address)
            if after > before:
                return before, after
            time.sleep(0)
        self.fail(f'CPU 0 arrêté pendant le démarrage du CPU {self.cpu}')

    def start_active(self, client):
        vm = self.vm
        vm.context_restore(self.accepted)
        vm.ctl_flush_tb()
        self.assertEqual(vm.cpr_read(*p.TPIDR), self.slot)
        self.assertEqual(r.gate(vm, self.slot), ENTRY_WAIT)
        self.assertEqual(u64(vm, self.page+16), 0)
        self.until(HOST+smp.INVOKE, HOST+p.ENTER_SECONDARY)
        client.begin.wait()
        self.until(HOST+p.ENTER_SECONDARY, FINISH)
        self.assertEqual(r.gate(vm, self.slot), ADMITTED)
        self.assertEqual(vm.mem_read(STARTED+self.slot, 1), bytes(1))
        self.assertEqual(vm.mem_read(CORE_DATA+32*self.cpu, 4), struct.pack('<I', 2))
        client.begin.wait()
        self.sample = self.advancing(client.progress)
        if self.cpu == 11 and client.mode == 'admitted':
            self.assertEqual(self.entries[-1], ENTER)
            return threading.get_ident()

        self.until(FINISH, LDSETAL)
        self.assertEqual(vm.mem_read(LDSETAL, 4), struct.pack('<I', 0xf8e83128))
        self.assertEqual((vm.reg_read(X0+9), vm.reg_read(X0+8)), (IN_GUEST, 1 << self.slot))
        with vm.shared_ram.mask_lock:
            self.until(LDSETAL, LDSETAL+4)
        if self.cpu == 11 and client.mode in ('publishing', 'race'):
            self.assertEqual(r.gate(vm, self.slot), COMMITTED)
            self.assertEqual(vm.mem_read(CORE_DATA+32*self.cpu, 4), struct.pack('<I', 2))
            return threading.get_ident()
        self.until(LDSETAL+4, self.page)
        self.assertEqual(vm.reg_read(PS) & 31, 5)
        self.assertEqual(tuple(vm.reg_read(X0+i) for i in range(5)), (self.page, 0, 0, 0, self.page))
        self.assertEqual(r.gate(vm, self.slot), COMMITTED)
        self.assertEqual(self.entries[-2:], [ENTER, ERET])
        client.el1.wait()
        if self.cpu != 11 or client.mode != 'silent':
            self.until(self.page, self.page+4)
            self.assertEqual(u64(vm, self.page+16), self.page)
        return threading.get_ident()

    def resume_late(self, mode):
        vm = self.vm
        self.assertEqual(u64(vm, self.page+16), 0)
        if mode == 'admitted':
            self.assertEqual(vm.reg_read(PC), FINISH)
            self.until(FINISH, PARK)
            self.assertNotIn(ERET, self.entries)
            self.assertEqual(u64(vm, self.page+16), 0)
        else:
            resume = LDSETAL+4 if mode == 'publishing' else self.page
            self.assertEqual(vm.reg_read(PC), resume)
            self.until(resume, self.page+4)
            self.assertEqual(vm.reg_read(PS) & 31, 5)
            self.assertEqual(u64(vm, self.page+16), self.page)
            self.assertEqual(vm.mem_read(CORE_DATA+32*self.cpu, 4), bytes(4))


class Eleven(Batch):
    cpus = range(1, 12)
    core_type = ActiveCore
    clock_type = ActiveClock

    def __init__(self, stage, ref, image, mode):
        super().__init__(stage, ref, image, False)
        self.mode = mode
        self.pulses = 0
        self.jobs = []
        self.begin = threading.Barrier(11, timeout=8)
        self.el1 = threading.Barrier(10 if mode in ('admitted', 'publishing', 'race') else 11, timeout=8)

    def pulse(self, vm, access, addr, size, value, data):
        require(vm.reg_read(PS) & 31 == 5 and not vm.cpr_read(*p.TPIDR), 'progression hors CPU 0 EL1h')
        require(size == 8 and value == self.pulses+1, 'compteur de la sonde Mu')
        self.pulses = value
        if value == 1:
            require(self.pending_seen == self.targets.keys(), 'lot incomplet')
            for core in self.cores.values():
                require(r.gate(vm, core.slot) == ENTRY_WAIT, 'départ anticipé')
            self.jobs = [self.pool.submit(c.start_active, self) for c in self.cores.values()]
        # Céder du temps hôte sans arrêter ni réécrire le contexte du primaire.
        if value % 4 == 0:
            time.sleep(0)

    def participating(self, cpu):
        return self.mode != 'admitted' or cpu != 11

    def in_guest(self, cpu):
        return self.participating(cpu)

    def launch(self):
        # Le hook SMC de Batch atteint cette étape à la première interrogation
        # qui suit la boucle UEFI. Les fils sont déjà lancés par la sonde.
        require(len(self.jobs) == 11, 'sonde inactive')
        threads = {job.result(timeout=12) for job in self.jobs}
        require(len(threads) == 11 and threading.get_ident() not in threads, 'fils réutilisés')
        require(u64(self.vm, self.progress) == self.pulses, 'compteur partagé')
        for c in self.cores.values():
            a, b = c.sample
            require(0 < a < b <= self.pulses, 'aucune progression du primaire')
        self.mask = 1 | sum(1 << c.slot for c in self.cores.values()
                            if self.in_guest(c.cpu))
        check_lock(self.vm, False, self.mask)
        if self.mode != 'normal':
            require(self.pulses == 8192, 'attente écourtée')
            self.clock.now += self.clock.hz

    def observe(self, vm, pc, size, data):
        super().observe(vm, pc, size, data)
        # Le résultat SMC est fixé. Le CPU 11 confirme avant la lecture de la page.
        if self.mode == 'race' and pc == RETURN and len(self.calls) == 50:
            require(self.calls[-1] == (p.INFO64, self.stage.affinities[11], 0, 0, 2),
                    'transition hors de la dernière consultation')
            self.cores[11].resume_late('publishing')

    def run_guest(self, entry):
        Console.run(self, entry)

    def run(self, entry):
        with ThreadPoolExecutor(max_workers=11) as self.pool:
            self.run_guest(entry)
        self.verify_active()

    def verify_active(self):
        vm = self.vm
        lost = self.mode == 'admitted'

        def state(cpu):
            if cpu != 11:
                return 0
            return {'admitted': 1, 'publishing': 2}.get(self.mode, 0)

        expected = [(p.ON64, target, self.cores[cpu].page, self.cores[cpu].page, 0)
                    for target, cpu in self.targets.items()]
        for pending in (True, False):
            expected.extend((p.INFO64, target, 0, 0, 2 if pending else state(cpu))
                            for target, cpu in self.targets.items())
        if self.mode == 'race':
            expected[-1] = (p.INFO64, self.stage.affinities[11], 0, 0, 2)
            expected.append((p.INFO64, self.stage.affinities[11], 0, 0, 0))
        require(self.calls[17:] == expected and not self.path, 'réponses des onze CPU')
        delayed = self.mode not in ('normal', 'race')
        marker = MARKERS[self.mode]
        require(self.tx.count(marker) == 1 and b'Shell>' in self.tx.split(marker)[1] and
                (b'start failed: Time out' in self.tx) == delayed, 'verdict EFI')
        for cpu, core in self.cores.items():
            off = lost and cpu == 11
            silent = delayed and cpu == 11
            require(r.gate(vm, core.slot) == (ADMISSION_EXPIRED if off else COMMITTED) and
                    vm.mem_read(CORE_DATA+32*cpu, 4) == struct.pack('<I', state(cpu)) and
                    vm.mem_read(STARTED+core.slot, 1) == bytes([not off]) and
                    u64(vm, core.page+16) == (0 if silent else core.page), 'état avant reprise')
        if delayed:
            self.cores[11].resume_late(self.mode)
        self.stage.expected_parked = 1 << p.SLOTS[11] if lost else 0
        self.stage.final_mask = self.mask
        require(u64(vm, OBSERVED) == self.stage.expected_parked and
                vm.mem_read(ACTIVE, 4) == bytes(4), 'quarantaine inattendue')
        check_lock(vm, False, self.mask)
        print(len(self.calls), 'SMC depuis Mu,', marker.decode(), 'CPU 0 actif,', self.pulses, 'tours')


if __name__ == '__main__':
    mode = sys.argv.pop(1)
    if mode not in MARKERS:
        raise SystemExit('Mode attendu parmi ' + ', '.join(MARKERS))
    main(stage2=Active, probe_args=('--active',), shared=Shared(),
         console_factory=lambda *args: Eleven(*args, mode))
