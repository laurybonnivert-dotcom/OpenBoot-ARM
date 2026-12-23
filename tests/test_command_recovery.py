"""Injecter une panne dans la commande sum lancée sur la console de Mu."""
import signal
import struct
import sys
import threading
import time

from test_shell_failover import Backup, Failover, FailoverPlatform, Memory
from test_psci_timer import TimedLoad, timer, run_bounded
from mu_boot import arm, require, uni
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


# Propriétaire attendu et moteurs secondaires suspendus à mi-lot.
CASES = {
    'normal': (0, ()), 'single': (1, ()), 'dual': (2, (1,)),
    'late': (2, (1,)), 'timer': (2, (1,)), 'arbiter': (0, (2,)),
    'triple': (3, (1, 2)), 'before': (3, (1,)), 'after': (2, (1,)),
    'stack': (2, (1,)), 'lost': (3, (1,)), 'loststack': (3, (1,)),
    'revoked': (3, (1,)), 'race': (2, (1,)), 'committed': (2, (1,)),
}


class Candidate(Backup):
    def prepare_timer(self, client):
        super().prepare_timer(client)
        if self.cpu in client.candidates:
            client.watch_claim(self.vm, self.cpu)

    def advance_timer(self, client):
        if self.cpu not in client.fault_cpus or self.cpu in client.stopped:
            active = super().advance_timer(client)
            if self.cpu == 2 and client.halted is not None:
                return False
            return active
        # Chaque moteur ciblé a son verrou de tranche. Le primaire ne les
        # prend que s’ils sont déjà tous disponibles au même demi-lot.
        with client.slices[self.cpu]:
            if not client.snapshots:
                return super().advance_timer(client)
            vm = self.vm
            pc = vm.reg_read(PC)
            require(self.page+32 <= pc < self.page+128 and vm.reg_read(PS) & 31 == 5
                    and self.counter.phase == 0, f'CPU {self.cpu} hors calcul')
            ticks = self.counter.total
            snap = client.snapshots[self.cpu]
            require(snap == vm.mem_read(self.page, 4096), 'injection décalée')
            client.stopped.add(self.cpu)
            if client.scenario == 'timer':
                vm.mem_write(self.page+184, struct.pack('<Q', 1))
                return super().advance_timer(client)
        while not client.wake.wait(0.02):
            if client.abort.is_set():
                return False
            require(time.monotonic() < client.deadline, 'gel secondaire non borné')
            if client.elapsed:
                break
        require(vm.reg_read(PC) == pc and snap == vm.mem_read(self.page, 4096)
                and self.counter.total == ticks, f'activité du CPU {self.cpu} figé')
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
    candidates = (1, 2, 3)
    core_type = Candidate
    prefix = COMMAND+f' sum {BATCHES}\r'.encode()
    after_command = b'echo OB_CPU2_SEUL\r'
    freeze_offset = 128
    loop_offset = 1024
    loop_size = 192

    def __init__(self, *args):
        super().__init__(*args)
        self.owner, self.fault_cpus = CASES[self.scenario]
        self.stage.owner = self.owner
        self.worker_first = self.owner+1
        self.slices = {cpu: threading.Lock() for cpu in self.fault_cpus}
        self.snapshots = {}
        self.stopped = set()
        self.wake = threading.Event()
        self.issued = False
        self.atomic = threading.Lock()
        self.claims = []
        self.claimed = threading.Event()
        self.resumed = threading.Event()
        self.revoking = threading.Event()
        self.sealed = threading.Event()
        self.halted = None
        self.commits = []
        self.moves = []
        self.hold = None

    def workers(self):
        return [i for i in super().workers() if i not in self.fault_cpus]

    def pulse(self, vm, access, addr, size, value, data):
        super().pulse(vm, access, addr, size, value, data)
        if value == 1:
            self.watch_claim(vm, 0)

    def watch_claim(self, vm, cpu):
        # Comme pour LDSETAL à l’admission, Unicorn ne garantit pas
        # l’atomicité entre moteurs. Seule l’instruction CASAL est sérialisée.
        pc = self.pages[cpu]+1536
        require(vm.mem_read(pc, 4) == bytes.fromhex('0dfef1c8'), 'CASAL inattendu')
        vm.hook_add(uni.UC_HOOK_CODE, self.before_claim, cpu, begin=pc, end=pc)
        vm.hook_add(uni.UC_HOOK_CODE, self.after_claim, cpu, begin=pc+4, end=pc+4)

        restore = self.pages[0]+512
        code = bytes(vm.mem_read(restore, 512))
        commit = bytes.fromhex('07fef1c8')  # CASAL X17, X7, [X16]
        require(code.count(commit) == 1, 'validation de pile introuvable')
        pc = restore+code.index(commit)
        vm.hook_add(uni.UC_HOOK_CODE, self.before_commit, cpu, begin=pc, end=pc)
        vm.hook_add(uni.UC_HOOK_CODE, self.after_commit, cpu, begin=pc+4, end=pc+4)
        lock = self.pages[4]+3104
        vm.hook_add(uni.UC_HOOK_MEM_WRITE, self.observe_lock, cpu, begin=lock, end=lock)
        if cpu == 2 and self.scenario in ('stack', 'loststack', 'revoked'):
            if self.scenario == 'revoked':
                park = restore+code.index(bytes.fromhex('5f2003d5'))
                vm.hook_add(uni.UC_HOOK_CODE, self.halt, cpu, begin=park, end=park)
            switch = bytes.fromhex('5f010091')  # MOV SP, X10
            require(code.count(switch) == 1, 'changement de pile introuvable')
            resumed = restore+code.index(switch)+4
            vm.hook_add(uni.UC_HOOK_CODE, self.pause_stack, begin=resumed, end=resumed)

    def observe_lock(self, vm, access, addr, size, value, cpu):
        require(size == 8, 'largeur du verrou')
        self.moves.append((cpu, value))

    def before_commit(self, vm, pc, size, cpu):
        require(vm.reg_read(arm.UC_ARM64_REG_X17) == 17+cpu and
                vm.reg_read(arm.UC_ARM64_REG_X7) == cpu+1 and
                vm.reg_read(arm.UC_ARM64_REG_X16) == self.pages[0]+144, 'validation invalide')
        if cpu == 2 and self.scenario == 'race':
            # Laisser le CPU 3 atteindre sa tentative de révocation, puis
            # faire gagner la validation du CPU 2 à une instruction près.
            self.hold = self.work(vm)
            require(self.revoking.wait(6), 'aucune tentative de révocation')
        require(self.atomic.acquire(timeout=3), 'validation bloquée')

    def after_commit(self, vm, pc, size, cpu):
        try:
            old = vm.reg_read(arm.UC_ARM64_REG_X17)
            self.commits.append((cpu, old))
            require(u64(vm, self.pages[0]+144) == (cpu+1 if old == 17+cpu else old),
                    'validation incohérente')
        finally:
            self.atomic.release()
        if cpu == 2 and self.scenario == 'race':
            self.sealed.set()
        if cpu == 2 and self.scenario == 'committed':
            self.hold = self.work(vm)
            require(not self.abort.wait(4.1) and u64(vm, self.pages[0]+144) == 3,
                    'propriétaire validé révoqué')
            self.check_pause(vm)

    def halt(self, vm, pc, size, cpu):
        require(cpu == 2 and self.halted is None, 'arrêt inattendu')
        self.halted = (pc, self.cores[cpu].counter.total)
        vm.emu_stop()

    def pause_stack(self, vm, pc, size, data):
        primary = self.pages[0]
        sp = vm.reg_read(arm.UC_ARM64_REG_SP)
        require(sp == u64(vm, primary+3520+104) and sp % 16 == 0 and
                vm.reg_read(PS) & 0x3cf == 0x3c5 and not vm.cpr_read(*timer.CTL),
                'pile ou masque de restauration incorrect')
        self.hold = self.work(vm)
        require(u64(vm, primary+144) == 19, 'pile non attribuée au CPU 2')
        if self.scenario == 'loststack':
            self.halt(vm, pc, size, 2)
            return
        if self.scenario == 'revoked':
            # Reprendre après la sortie de la commande, quand le CPU 3 utilise
            # déjà la pile. Aucune lecture ou écriture sur cette pile ne passe.
            def forbidden(*args):
                raise AssertionError('ancien propriétaire sur la pile de Mu')
            vm.hook_add(uni.UC_HOOK_MEM_READ | uni.UC_HOOK_MEM_WRITE, forbidden,
                        begin=sp-4096, end=sp+4095)
            require(self.resumed.wait(10), 'absence de relève après changement de pile')
            self.check_pause(vm)
            return
        frame = bytes(vm.mem_read(sp, 128))
        require(not self.abort.wait(2.1), 'arrêt pendant la restauration')
        require(u64(vm, primary+144) == 19 and vm.mem_read(sp, 128) == frame and
                not self.prompts and END not in self.tx, 'pile ou console modifiée')
        self.check_pause(vm)
        print('Pile restaurée, 128 octets inchangés pendant 2,1 s')

    def check_pause(self, vm):
        require(all(x < y and m < n for (x, m), (y, n) in zip(self.hold, self.work(vm))),
                'travailleur arrêté pendant la suspension du CPU 2')

    def before_claim(self, vm, pc, size, cpu):
        expected = 19 if cpu == 3 and self.scenario in ('lost', 'loststack', 'revoked', 'race') else 0
        require(vm.reg_read(arm.UC_ARM64_REG_X17) == expected and
                vm.reg_read(arm.UC_ARM64_REG_X13) == cpu+17 and
                vm.reg_read(arm.UC_ARM64_REG_X16) == self.pages[0]+144, 'opérandes CASAL')
        if cpu:
            now = vm.cpr_read(3, 3, 14, 0, 1)
            if expected:
                require(now-u64(vm, self.pages[cpu]+3096) >= 3*self.clock.hz,
                        'révocation prématurée')
                self.check_pause(vm)
                if self.scenario == 'race':
                    self.revoking.set()
                    require(self.sealed.wait(2), 'validation concurrente absente')
            else:
                require(now-u64(vm, self.pages[cpu]+208) >= (cpu+1)*self.clock.hz,
                        'candidature prématurée')
        if cpu == 2 and self.scenario == 'before':
            require(not self.claimed.is_set(), 'CPU 2 déjà dépassé')
            self.hold = self.work(vm)
            require(self.claimed.wait(6), 'aucune relève du CPU 2')
        require(self.atomic.acquire(timeout=3), 'CASAL bloqué')

    def after_claim(self, vm, pc, size, cpu):
        previous = vm.reg_read(arm.UC_ARM64_REG_X17)
        try:
            self.claims.append((cpu, previous))
            expected = vm.reg_read(arm.UC_ARM64_REG_X14)
            require(u64(vm, self.pages[0]+144) == (cpu+17 if previous == expected else previous),
                    'CASAL incohérent')
        finally:
            self.atomic.release()
        if not previous:
            self.claimed.set()
        if cpu == 2 and self.scenario == 'lost':
            self.hold = self.work(vm)
            self.halt(vm, pc, size, cpu)
            return
        if cpu == 2 and self.scenario == 'after':
            self.hold = self.work(vm)
            require(not self.abort.wait(2.1), 'arrêt pendant le transfert')
            require(u64(vm, self.pages[0]+144) == 19, 'pile réattribuée')
        if cpu == 2 and self.hold is not None:
            self.check_pause(vm)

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
            self.resumed.set()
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
        lock = self.pages[4]+3104
        require(u64(vm, lock) == 1 and u64(vm, lock+8) == (1 << 64)-1 and
                not u64(vm, lock+16) and u64(vm, lock+24) and not u64(vm, lock+40),
                'section critique ou refus du lecteur absent')
        self.refusals = u64(vm, lock+24)
        self.done = u64(vm, page+136)
        n = self.done*SIZE
        require(0 < self.done < BATCHES and u64(vm, page+3072+8*(self.done & 1)) == total(n)
                and value == total(n+SIZE//2), 'gel hors du demi-lot attendu')
        require(self.tx.count(BEGIN) == 1 and END not in self.tx and self.tx.count(PROMPT) == 1,
                'commande inactive')
        # Ne jamais retenir le CPU 0 en attendant une tranche du CPU 1.
        # Choisir un autre demi-lot si le prochain PPI est déjà imminent.
        held = []
        try:
            for lock in self.slices.values():
                if not lock.acquire(blocking=False):
                    return
                held.append(lock)
            if vm.cpr_read(*timer.CVAL)-vm.cpr_read(3, 3, 14, 0, 1) < self.clock.hz//200:
                return
            self.snapshots = {i: bytes(vm.mem_read(self.pages[i], 4096)) for i in self.fault_cpus}
            self.stopped_at = time.monotonic()
            super().freeze(vm, access, addr, size, value, data)
        finally:
            for lock in held:
                lock.release()

    def finish_normal(self, vm, primary):
        # La commande se termine seule lorsque son dernier lot est publié.
        require(u64(vm, primary+240) == BATCHES, 'argument du shell')

    def return_old(self):
        super().return_old()
        self.wake.set()
        # Ne soumettre la deuxième commande qu’après un nouveau lot et un PPI.
        page = self.pages[1]
        work, = struct.unpack_from('<Q', self.snapshots[1], 136)
        ticks, = struct.unpack_from('<Q', self.snapshots[1], 176)
        limit = time.monotonic()+3
        while u64(self.vm, page+136) <= work or u64(self.vm, page+176) <= ticks:
            require(time.monotonic() < limit and not self.abort.wait(0.01), 'CPU 1 sans reprise')

    def participating(self, cpu):
        if self.triggered and self.scenario == 'arbiter' and cpu == 2:
            return False
        if self.scenario == 'before' and cpu == 2:
            return True
        if cpu == 1 and (self.scenario == 'timer' or self.wake.is_set()):
            return True
        return super().participating(cpu)

    def verify_active(self):
        super().verify_active()
        commits = [(self.owner, self.owner+17)]
        if self.scenario == 'revoked':
            commits.append((2, 4))
        require(self.commits == commits, f'validation de pile {self.commits}')
        if self.scenario in ('lost', 'loststack', 'revoked'):
            c = self.cores[2]
            require(self.halted == (c.vm.reg_read(PC), c.counter.total), 'CPU 2 encore actif')
            if self.scenario == 'revoked':
                require(not c.vm.cpr_read(*timer.CTL), 'minuteur du perdant actif')
        record = self.pages[4]+3104
        lock, value, writer, misses, observed, source = struct.unpack('<6Q', self.vm.mem_read(record, 48))
        require(self.moves == [(0, 1), (self.owner, self.owner+1), (self.owner, 0)],
                f'transfert de verrou {self.moves}')
        require(not lock and misses > self.refusals and value == observed == total(BATCHES*SIZE) and
                writer == source == self.owner+1, 'lecture sous verrou incorrecte')
        print('Validation', self.commits, 'verrou', self.moves, 'refus CPU 4', misses)

    def verify_return(self):
        TimedLoad.verify_return(self)
        done = self.done if self.owner else BATCHES
        result = f'OB_SUM_END CPU{self.owner} {done:04d} {total(BATCHES*SIZE):016d}'.encode()
        require(self.tx.count(BEGIN) == self.tx.count(END) == self.tx.count(result) == 1 and
                self.tx.index(BEGIN) < self.tx.index(result) < self.tx.index(PROMPT, self.tx.index(BEGIN))
                and self.consumed.count(self.prefix) == 1, 'commande rejouée ou somme incorrecte')
        expected = [(self.owner, 0)]
        if self.scenario == 'before':
            # Le perdant peut revoir la réservation ou la validation.
            require(len(self.claims) == 2 and self.claims[1] in ((2, 20), (2, 4)),
                    'retour du perdant')
            expected.append(self.claims[1])
        if self.scenario in ('lost', 'loststack', 'revoked'):
            expected = [(2, 0), (3, 19)]
        if self.scenario == 'race':
            expected = [(2, 0), (3, 3)]
        require(self.claims == expected, f'réservations inattendues {self.claims}')
        paused = ('before', 'after', 'stack', 'lost', 'loststack', 'revoked', 'race', 'committed')
        require((self.hold is not None) == (self.scenario in paused),
                'suspension du transfert manquée')
        print('CASAL (CPU, valeur précédente)', self.claims)
        if self.fault_cpus:
            require(self.stopped == set(self.fault_cpus) and self.stopped_at < self.first and
                    self.first-self.stopped_at >= 1.8, 'pannes sans chevauchement')
            if self.scenario == 'timer':
                page = self.pages[1]
                before, = struct.unpack_from('<Q', self.snapshots[1], 136)
                require(u64(self.vm, page+136) > before and u64(self.vm, page+192) ==
                        u64(self.vm, page+176) > 0, 'minuteur du CPU 1 encore actif')
            else:
                print('Gel simultané avant la première invite', round(self.first-self.stopped_at, 3), 's')
        print('Commande sum, lots validés', done, 'sur', BATCHES, 'résultat', total(BATCHES*SIZE))


if __name__ == '__main__':
    mode = sys.argv.pop(1)
    require(TIMER_PARK and mode in CASES,
            'OB_TIMER_PARK=1 et scénario de commande requis')
    signal.alarm(85)
    main(stage2=FailoverPlatform, probe_args=('--command',), shared=Memory(),
         console_factory=lambda *args: SumCommand(*args, 9, mode))
    signal.alarm(0)
