"""Reprendre Mu au point de retour de la sonde sans déplacer un moteur hôte."""
import signal
import struct
import sys
import threading
import time

from test_primary_watch import Primary
from test_psci_timer import Platform, TimedLoad, run_bounded, timer
from test_timer_watch import WatchedCore, WatchedCounter, GLOBAL, IPI, reject_global
from test_mu_parallel import Shared, hook
from mu_boot import COMMANDS, UART, FB, DISK, PCI, require, uni, arm
from mu_console import PC, PS, PROMPT
from mu_handoff import main
from mu_layout import TIMER_PARK
from mu_sync import u64, check_lock
from mu_stop import ACTIVE, OBSERVED

COMMAND = b'echo OB_REPRISE_OK\r'
AFTER = b'echo OB_CPU1_SEUL\r'


class Memory(Shared):
    extra_regions = (UART, FB, DISK, PCI)


class FailoverPlatform(Platform):
    trace_prefix = 'mu-failover.'

    def verify_timer(self):
        if self.owner == 0:
            return super().verify_timer()
        # Le CPU 0 n'est plus le porteur du minuteur du shell.
        ctl = self.vm.cpr_read(*timer.CTL)
        due = self.vm.cpr_read(*timer.CVAL)
        print('CNTP du CPU 0', ctl, 'échéance inchangée', due == self.frozen_due)
        # ISTATUS dépend de l’avancement du moteur gelé. Le CPU 0 reste ON.
        require((ctl == 0 if self.parked else ctl in (1, 5) and due == self.frozen_due)
                and self.deadlines and all(0 < a < b for a, b in zip(self.deadlines, self.deadlines[1:])),
                'état du minuteur de l’ancien primaire')


class MovingCounter(WatchedCounter):
    def alternate(self, vm, vector):
        hook(vm, self.observe, vector)

    def observe(self, vm, pc, size, data):
        if self.phase == 1:
            vector = vm.reg_read(arm.UC_ARM64_REG_VBAR_EL1)+0x280
            require(pc == vector, 'mauvais vecteur après transfert')
            self.route = (self.route[0], vector, *self.route[2:])
        super().observe(vm, pc, size, data)


class Backup(WatchedCore):
    def prepare_timer(self, client):
        if self.cpu not in client.candidates:
            return super().prepare_timer(client)
        vm = self.vm
        hook(vm, reject_global, *GLOBAL, IPI)
        self.counter = MovingCounter(vm, self.slot, self.page+0xa80,
                                     lambda: client.prompt_tick(vm, self.counter))
        self.counter.alternate(vm, client.firmware_vector)
        vm.hook_add(uni.UC_HOOK_MEM_WRITE, client.write, begin=UART+32, end=UART+32)
        vm.hook_add(uni.UC_HOOK_MEM_READ, client.read, begin=UART+36, end=UART+36)

    def advance_timer(self, client):
        if self.cpu != client.owner:
            return super().advance_timer(client)
        vm = self.vm
        self.run_slice(client)
        if client.shell.is_set():
            self.counter.verify(vm)
            require(vm.cpr_read(*timer.CTL) == 1 and vm.cpr_read(3, 0, 1, 0, 0) & 1,
                    'minuteur ou MMU du remplaçant')
            return False
        return True

    def run_slice(self, client):
        self.vm.emu_start(self.vm.reg_read(PC), 0, count=2000000)


class Failover(Primary):
    primary_counter = MovingCounter
    core_type = Backup
    candidates = (1,)
    worker_first = 2
    prefix = b''
    after_command = AFTER
    loop_offset = 32
    loop_size = 96

    def __init__(self, *args):
        super().__init__(*args)
        self.shell = threading.Event()
        self.owner = 0 if self.scenario == 'normal' else 1
        self.stage.owner = self.owner
        self.stage.parked = False
        self.prompts = 0
        self.proofs = []
        self.queued = False
        self.reply = threading.Event()
        self.released = threading.Event()
        self.invites = []

    def pulse(self, vm, access, addr, size, value, data):
        if value == 1:
            self.firmware_vector = vm.reg_read(arm.UC_ARM64_REG_VBAR_EL1)+0x280
        super().pulse(vm, access, addr, size, value, data)
        if value == 1:
            self.counter.alternate(vm, self.pages[0]+0xa80)

    def write(self, vm, access, addr, size, value, data):
        self.tx.append(value & 255)
        require(len(self.tx) < 1024*1024, 'trace trop longue')
        if not self.tx.endswith(PROMPT):
            return
        require(vm.cpr_read(*timer.TPIDR) == self.owner and vm.reg_read(PS) & 31 == 5 and
                vm.reg_read(arm.UC_ARM64_REG_VBAR_EL1)+0x280 == self.firmware_vector and
                u64(vm, self.pages[0]+144) == self.owner+1, 'source ou vecteur du shell')
        self.prompts += 1
        self.invites.append(self.work(vm))
        self.prompt_time = time.monotonic()
        if self.prompts == 1:
            self.first = self.prompt_time
            self.shell_counter = self.cores[self.owner].counter if self.owner else self.counter
            self.ticks_at_prompt = self.shell_counter.total
            self.mark = len(self.tx)
        else:
            expected = COMMAND if self.prompts == 2 else self.after_command
            received = self.prefix + COMMAND + (self.after_command if self.prompts == 3 else b'')
            require(self.prompts <= 3 and self.consumed == received
                    and self.tx[self.mark:].count(expected[5:-1]) == 2, 'commande sans réponse')
            if self.scenario == 'late' and self.prompts == 2:
                self.mark = len(self.tx)
                self.queued = False
                self.reply.set()
            else:
                self.shell.set()
                vm.emu_stop()

    def prompt_tick(self, vm, counter):
        if ((self.prompts == 1 or self.prompts == 2 and self.released.is_set())
                and not self.queued and counter is self.shell_counter
                and time.monotonic()-self.prompt_time >= 1.05):
            self.queued = True
            self.pending.extend(COMMAND if self.prompts == 1 else self.after_command)
            vm.mem_write(UART+16, b'\x07')

    def workers(self):
        return range(self.worker_first, 12)

    def work(self, vm):
        return [(u64(vm, self.pages[i]+136), u64(vm, self.pages[i]+176)) for i in self.workers()]

    def participating(self, cpu):
        return not self.triggered or cpu >= (self.worker_first if self.owner else 1)

    def in_guest(self, cpu):
        return True

    def on_tick(self):
        if not self.triggered:
            super().on_tick()
        else:
            self.prompt_tick(self.vm, self.counter)

    def finish_normal(self, vm, primary):
        vm.mem_write(primary+240, struct.pack('<Q', 1))

    def execute_guest(self, entry):
        TimedLoad.execute_guest(self, entry)
        require(self.triggered and len(self.calls) == 39 and not self.path,
                'absence de suspension pendant la charge')
        vm, primary = self.vm, self.pages[0]
        self.stage.frozen_due = vm.cpr_read(*timer.CVAL)
        require(vm.cpr_read(*timer.CTL) == 1 and self.stage.frozen_due > self.counter.last,
                'gel avec échéance déjà consommée')
        self.fixed_pc = vm.reg_read(PC)
        start = primary+self.loop_offset
        require(start <= self.fixed_pc < start+self.loop_size, 'gel hors page privée')
        snap = bytes(vm.mem_read(primary, 4096))
        self.start_freeze = time.monotonic()
        self.proofs.append(self.work(vm))
        if not self.owner:
            self.finish_normal(vm, primary)
            run_bounded(vm, self.fixed_pc, 12)
        else:
            ready = self.reply if self.scenario == 'late' else self.shell
            while not ready.wait(0.1):
                require(not self.abort.is_set() and time.monotonic()-self.start_freeze < 15,
                        'aucune réponse du remplaçant')
                if time.monotonic()-self.start_freeze >= len(self.proofs) and not self.prompts:
                    self.proofs.append(self.work(vm))
            require(vm.reg_read(PC) == self.fixed_pc and
                    vm.mem_read(primary, 4096) == snap[:144]+struct.pack('<Q', self.owner+1)+snap[152:],
                    'modification du primaire gelé')
        if self.scenario == 'late':
            self.return_old()
            self.released.set()
            require(self.shell.wait(8), 'shell indisponible après le retour du CPU 0')
        require(self.shell.is_set() and u64(vm, primary+144) == self.owner+1, 'propriétaire')
        remaining = max(1.05, self.started+self.seconds-time.monotonic())
        require(not self.abort.wait(remaining), 'arrêt d’un secondaire')
        self.proofs.append(self.work(vm))
        self.elapsed = time.monotonic()-self.started
        for cpu, page in enumerate(self.pages[1:], 1):
            if self.participating(cpu):
                vm.mem_write(page+144, struct.pack('<Q', 1))

    def return_old(self):
        vm, primary = self.vm, self.pages[0]
        # Le CPU 0 poursuit sa propre boucle après la reprise du shell.
        code = vm.mem_read(primary+512, 512)
        pc = primary+512+code.index(struct.pack('<I', 0xd503205f))
        hook(vm, lambda cpu, *_: cpu.emu_stop(), pc)
        vm.ctl_flush_tb()
        run_bounded(vm, self.fixed_pc, 3)
        require(vm.reg_read(PC) == pc and not vm.cpr_read(*timer.CTL)
                and u64(vm, primary+248) == 1, 'ancien primaire encore actif')
        self.stage.parked = True

    def verify_return(self):
        TimedLoad.verify_return(self)
        require(self.tx.count(b'OB_MU_SHELL_CPU') == 1 and
                f'OB_MU_SHELL_CPU{self.owner}'.encode() in self.tx, 'retour de sonde incorrect')

    def verify_active(self):
        self.launch()
        self.stage.final_mask = self.full
        check_lock(self.vm, False, self.full)
        require(not u64(self.vm, OBSERVED) and not any(self.vm.mem_read(ACTIVE, 4)),
                'arrêt collectif')
        reports = self.reports()
        delay = reports[max(self.owner-1, 0)][2]/self.clock.hz
        require((2 <= delay < 3) if self.owner else not any(row[2] for row in reports),
                'alerte du remplaçant')
        before, last = self.proofs[0], self.proofs[-1]
        first, second = self.invites[:2]
        require(self.queued and self.shell_counter.total > self.ticks_at_prompt,
                'le shell ne reçoit plus de PPI')
        intervals = list(zip(self.invites, self.invites[1:]))
        intervals.append((self.invites[-1], last))
        if self.owner or self.prefix:
            intervals.append((before, first))
        if self.owner:
            intervals.extend(zip(self.proofs[:-2], self.proofs[1:-1]))
        for a, b in intervals:
            require(all(x < y and m < n for (x, m), (y, n) in zip(a, b)),
                    'interruption d’un travailleur')
        gap = max(self.cores[i].counter.max_gap for i in self.workers())
        require(gap < 1, 'retard du minuteur des autres CPU')
        print(f'Shell CPU {self.owner}, alerte {delay:.3f} s, {self.prompts-1} commande(s) confirmée(s), '
              f'ancien primaire en attente {self.stage.parked}')
        print('Relève, première invite après', round(self.first-self.start_freeze, 3),
              's, lots et PPI des travailleurs entre les deux invites',
              sum(b-a for (a, _), (b, _) in zip(first, second)),
              sum(b-a for (_, a), (_, b) in zip(first, second)))
        print(f'Observateurs CPU {list(self.workers())}, écart FIQ maximal', round(gap, 3),
              's, lots et PPI du gel à la première invite',
              sum(b-a for (a, _), (b, _) in zip(before, first)),
              sum(b-a for (_, a), (_, b) in zip(before, first)))


if __name__ == '__main__':
    mode = sys.argv.pop(1)
    require(TIMER_PARK and mode in ('normal', 'frozen', 'late'), 'OB_TIMER_PARK=1 normal|frozen|late')
    signal.alarm(80)
    main(stage2=FailoverPlatform, probe_args=('--failover',), shared=Memory(), startup=COMMANDS,
         console_factory=lambda *args: Failover(*args, 7, mode))
    signal.alarm(0)
