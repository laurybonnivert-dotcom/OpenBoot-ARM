"""Charge de Mu avec admission PSCI et minuteurs privés sur les douze cœurs."""
import signal
import struct
import sys
import threading
import time

# Sélectionner la disposition ELF avant les modules des sondes SMP.
import test_hv_timer as timer
from test_mu_active import ActiveCore
from test_mu_load import Load
from test_mu_parallel import Shared, hook
from test_mu_smc import ROUTE
from mu_boot import COMMANDS, PASS, arm, require, uni
from mu_console import PC, PROMPT, PS
from mu_handoff import HOST, main
from mu_retry import VECTOR
from mu_stage2 import HCR, Stage2
from mu_start import X0
from mu_sync import Host, u64

ESR = (3, 4, 5, 2, 0)
SMC = 0x5e000000


class Platform(timer.Timed):
    trace_prefix = 'psci-timer.'
    build = Stage2.build
    all_on = True
    step, path = 0, ()
    quiet = Host.quiet
    aliases = ((0x20ca0, 0xd53de229), (0x20fb4, 0xd53de328))
    fiq_regs = (0x20df8, 0x20e00, 0x21124, 0x2112c)

    def enable(self):
        super().enable()
        self.host = self
        self.shadow = {}
        # FIQ Apple lors de la reprise des SMC. CNTP reste géré par le moteur.
        for offset, op in self.aliases:
            require(struct.unpack_from('<I', self.text, offset)[0] == op, 'alias EL02')
            self.listen(offset, self.read_alias, op)
        for offset in self.fiq_regs:
            op, = struct.unpack_from('<I', self.text, offset)
            require(op in (0xd53df168, 0xd51df168), 'registre FIQ inconnu')
            self.listen(offset, self.apple, op)
        self.vm.ctl_flush_tb()

    def read_alias(self, vm, pc, size, op):
        require(vm.reg_read(PS) & 31 == 9, 'lecture EL02 hors EL2')
        vm.reg_write(X0+(op & 31), vm.cpr_read(3, 3, 14, 2 if op == 0xd53de229 else 3, 1))
        vm.reg_write(PC, pc+4)

    def apple(self, vm, pc, size, op):
        require(vm.reg_read(PS) & 31 == 9, 'registre Apple hors EL2')
        if op == 0xd53df168:
            vm.reg_write(X0+8, self.shadow.get('fiq', 0))
        else:
            self.shadow['fiq'] = vm.reg_read(X0+8)
        vm.reg_write(PC, pc+4)

    def trace(self, vm, pc, size, user):
        if pc == HOST+timer.SYNC and vm.cpr_read(*ESR) == SMC:
            return
        super().trace(vm, pc, size, user)


class Counter:
    """Contrôler le cycle complet FIQ, vecteur invité, IAR, EOIR, puis réarmement."""
    fiq, iar, eoi = timer.FIQ, timer.IAR, timer.EOI

    def __init__(self, vm, slot, vector, sample=None):
        self.slot, self.sample = slot, sample
        self.route = (HOST+self.fiq, vector, HOST+self.iar, HOST+self.eoi)
        self.phase = self.total = self.last = 0
        hook(vm, self.observe, *self.route)

    def observe(self, vm, pc, size, data):
        require(pc == self.route[self.phase] and vm.cpr_read(*timer.TPIDR) == self.slot,
                f'ordre ou cible PPI, emplacement {self.slot}')
        if self.phase == 0:
            due = vm.cpr_read(*timer.CVAL)
            require(self.last < due <= vm.cpr_read(3, 3, 14, 0, 1) and
                    vm.cpr_read(*timer.CTL) == 5, 'échéance hors séquence')
            self.last = due
        elif self.phase == 1:
            require(vm.reg_read(PS) & 0x9f == 0x85 and vm.cpr_read(*HCR) & 128,
                    'IRQ hors EL1h')
        elif self.phase == 2:
            require(vm.cpr_read(*timer.LR, 0) & 0xffff == timer.TIMER, 'autre PPI')
        else:
            require(vm.reg_read(X0) == timer.TIMER and
                    vm.cpr_read(*timer.LR, 0) >> 62 == 2, 'EOIR hors séquence')
            self.total += 1
            if self.sample:
                self.sample()
        self.phase = (self.phase+1) % 4

    def verify(self, vm):
        require(self.phase == 0 and self.total >= 2 and not vm.cpr_read(*HCR) & 128 and
                not any(vm.cpr_read(*timer.LR, i) for i in range(8)), f'PPI résiduel {self.slot}')


class PeriodicCore(ActiveCore):
    native_gic = True

    def setup_cpu(self, cpu, client, page):
        super().setup_cpu(cpu, client, page)
        self.vm.cpr_write(3, 4, 12, 0, 0, VECTOR)

    def prepare_timer(self, client):
        self.counter = Counter(self.vm, self.slot, self.page+0xa80)

    def advance_timer(self, client):
        self.vm.emu_start(self.vm.reg_read(PC), 0, count=2000000)
        return True

    def start_active(self, client):
        try:
            thread = super().start_active(client)
            vm = self.vm
            self.prepare_timer(client)
            hook(vm, lambda cpu, *_: cpu.emu_stop(), self.page+8)
            vm.ctl_flush_tb()
            timer.TICKS(vm._uch, client.budget)
            while vm.reg_read(PC) != self.page+8:
                if client.abort.is_set():
                    return thread
                require(time.monotonic() < client.deadline, 'secondaire sans fin')
                if not self.advance_timer(client):
                    return thread
                if client.rest:
                    client.abort.wait(client.rest)
            self.counter.verify(vm)
            require(vm.reg_read(PS) & 31 == 5 and not vm.cpr_read(*timer.CTL) and
                    self.counter.total == u64(vm, self.page+176), 'compteur secondaire')
            return thread
        except Exception as exc:
            client.abort.set()
            raise RuntimeError(f'CPU {self.cpu}, PC {self.vm.reg_read(PC):#x}') from exc


class GuestClock:
    """Laisser ob_now lire CNTPCT, y compris pendant ON_PENDING."""
    def __init__(self, vm):
        self.hz = vm.cpr_read(3, 3, 14, 0, 0)
        self.attach(vm)

    def attach(self, vm):
        require(vm.cpr_read(3, 3, 14, 0, 0) == self.hz > 0, 'fréquence incohérente')


def run_bounded(vm, entry, seconds):
    # Le délai hôte reste indépendant de CNTP et des délais PSCI de l’invité.
    # Joindre le fil avant de réutiliser ce moteur lors d’une reprise du CPU 0.
    start = time.monotonic()
    watchdog = threading.Timer(seconds, vm.emu_stop)
    watchdog.start()
    try:
        vm.emu_start(entry, 0)
    finally:
        elapsed = time.monotonic() - start
        watchdog.cancel()
        watchdog.join()
    if elapsed >= seconds:
        raise TimeoutError(f'délai hôte de {seconds} s atteint après {elapsed:.3f} s')


class TimedLoad(Load):
    expect_timeout = False
    primary_counter = Counter
    use_gicc = True
    known_dxe = b'009FD50C000'
    clock_type = GuestClock
    core_type = PeriodicCore

    def __init__(self, stage, ref, image, seconds):
        super().__init__(stage, ref, image, seconds)
        self.budget = (seconds+20)*1000

    def write(self, vm, access, addr, size, value, user):
        self.tx.append(value & 255)
        require(len(self.tx) < 1024*1024, 'trace série trop longue')
        if self.tx.endswith(PROMPT):
            vm.emu_stop()

    def observe(self, vm, pc, size, data):
        # Le vecteur synchrone est également utilisé par le GICC du minuteur.
        if self.path or (pc == ROUTE[0] and vm.cpr_read(*ESR) == SMC):
            super().observe(vm, pc, size, data)

    def pulse(self, vm, access, addr, size, value, data):
        if value == 1:
            vector = vm.reg_read(arm.UC_ARM64_REG_VBAR_EL1)+0x280
            if not hasattr(self, "counter"):
                self.counter = self.primary_counter(vm, 0, vector, self.on_tick)
            timer.TICKS(vm._uch, self.budget)
        super().pulse(vm, access, addr, size, value, data)

    def on_tick(self):
        if self.elapsed:
            return
        if self.counter.total == 1:
            require(self.pulses == 1, 'première IRQ hors admission')
        self.sample_load()
        if self.elapsed:
            timer.TICKS(self.vm._uch, 0)

    def expect_tick(self, cpu):
        return True

    def check_sample(self, current):
        require(self.vm.reg_read(PS) & 31 == 9, 'mesure hors EOIR')
        self.check_ticks()

    def check_ticks(self):
        ticks = [self.counter.total, *(u64(self.vm, page+176) for page in self.pages[1:])]
        if hasattr(self, 'previous_ticks'):
            for cpu, (old, new) in enumerate(zip(self.previous_ticks, ticks)):
                require(new > old or not self.expect_tick(cpu), f'minuteur CPU {cpu} sans progression')
        self.previous_ticks = ticks

    def execute_guest(self, entry):
        run_bounded(self.vm, entry, self.seconds+50)

    def verify_return(self):
        require(self.tx.endswith(PROMPT) and self.tx.count(PASS) == 1 and self.elapsed,
                'retour de Mu')
        before, after = self.tx.split(PASS, 1)
        # Le FD de référence signale déjà cette image DXE avant la sonde.
        known = b'Image at ' + self.known_dxe + b' start failed: 00000001'
        if known in before:
            prefix = before.split(known, 1)[0].rsplit(b'Loading driver ', 1)
            require(len(prefix) == 2 and prefix[1].startswith(b'at 0x' + self.known_dxe + b' ') and
                    prefix[0].rsplit(b'Loading driver ', 1)[-1].startswith(
                        b'CB933912-DF8F-4305-B1F9-7B44FA11395C\r\n'), 'image DXE inconnue')
        require(before.count(b'start failed:') == before.count(known) <= 1 and
                after.count(b'start failed:') == after.count(b'start failed: Time out') ==
                int(self.expect_timeout), 'échec EFI inattendu')

    def run_guest(self, entry):
        try:
            self.execute_guest(entry)
            self.verify_return()
        except BaseException:
            self.abort.set()
            print(f'Arrêt à {self.vm.reg_read(PC):#x}, {len(self.calls)} SMC, '
                  f'{self.samples} intervalles, trajet {self.stage.steps[-8:]}')
            print('Étapes SMC en cours', len(self.path), 'moteurs secondaires', len(self.cores),
                  'ON_PENDING observés', len(self.pending_seen), 'tours du primaire', self.pulses)
            for job in self.jobs:
                if job.done():
                    job.result()
            raise
        self.counter.verify(self.vm)
        self.sent = self.counter.total
        expected = [8, 4, 0]+[12, 16]*self.sent if self.use_gicc else []
        require(self.sent == len(self.stage.deadlines) and
                self.stage.gicc == expected, 'séquence GICC primaire')
        counts = [self.sent, *(c.counter.total for c in self.cores.values())]
        print('PPI 17 acquittés CPU 0–11', counts, 'total', sum(counts))


if __name__ == '__main__':
    duration = int(sys.argv.pop(1))
    require(1 <= duration <= 600, 'durée entre 1 et 600 secondes')
    signal.alarm(duration+75)
    main(stage2=Platform, probe_args=('--timer-load',), shared=Shared(), startup=COMMANDS,
         console_factory=lambda *args: TimedLoad(*args, duration))
    signal.alarm(0)
