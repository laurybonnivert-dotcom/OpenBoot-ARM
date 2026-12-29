"""Profil hv_init avec CNTP et le SPI fictif du banc T6040."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import os
import signal
import struct
from pathlib import Path
import subprocess
import tempfile
import threading

if os.environ.get('OB_UC_EL2') != 'timer':
    raise SystemExit('Utiliser OB_UC_EL2=timer et scripts/build-emulator.sh --timer')
import test_hv_irq as base
from mu_boot import COMMANDS, PASS, UART, arm, require, uni
from mu_console import COMMAND, PC, PROMPT, PS, Console
from mu_handoff import ENTER, ERET, HOST, Profile, call, main
from mu_layout import TIMER_PARK
from mu_init import CNTHCTL, Init
from mu_stage2 import HCR, PAGE, POOL, VTCR, VTTBR
from test_mu_parallel import Shared
from test_mu_psci import SLOTS, TPIDR
from mu_start import START, STARTED, X0

INIT_SITES = (0x18068, 0x55c84, 0x5e4f8, 0x5acd8, 0x5b714, 0x3d7f8, 0x1ccd0,
              0x2c218, 0x2cc50, 0x18168, 0x181a0, 0x181a8, 0x181b8, 0x3e3bc,
              0x6a590, 0x3edd4, 0x3ef94, 0x423e0, 0x1f074, 0x182ec)
BIND, SYNC, IRQ, FIQ, IAR, EOI = 0x440b8, 0x1fe58, 0x234a0, 0x23840, 0x41bc8, 0x41ec4
TIMER, SPI = 17, 89
CTL, CVAL = (3, 3, 14, 2, 1), (3, 3, 14, 2, 2)
TICKS = base.uclib.uc_ob_ticks
TICKS.argtypes = [ctypes.c_void_p, ctypes.c_uint]
TICKS.restype = None


PROBE = 0x700000000
GATES = HOST+0xbbd160
LR = (3, 4, 12, 12)


def assemble(*flags, source='port/timer_guest.S'):
    with tempfile.TemporaryDirectory(dir='build') as d:
        obj, raw = Path(d)/'guest.o', Path(d)/'guest.bin'
        subprocess.run(['clang', '--target=aarch64-none-elf', '-c', *flags, source,
                        '-o', obj], check=True)
        subprocess.run(['cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin/llvm-objcopy',
                        '-O', 'binary', '-j', '.text', obj, raw], check=True)
        return raw.read_bytes()


class Timed(base.Native, Init):
    gicc_base = 0xf30000000
    spi = SPI
    vi_pmr = 0xff
    bind, irq, fiq, iar, eoi, panic = BIND, IRQ, FIQ, IAR, EOI, 0x3d2cc
    trace_prefix = 'hv-timer.'
    profile = Profile('audit/t6040-park.sha256' if TIMER_PARK else 'audit/t6040-timer.sha256',
                      0x8fc28 if TIMER_PARK else 0x8fc10, 0x95190 if TIMER_PARK else 0x95178,
                      0x5ba4c, 0x45268,
                      0x65478, 0x6c724, 0x614e0, 0x47f94)
    guest_hcr = Init.guest_hcr
    initial_cnthctl = 0xc03
    all_on = False
    retired = ()
    trace_points = (START, BIND, ENTER, SYNC, IRQ, FIQ, IAR, EOI, 0x784c,
                    0x7480, 0x7500, 0x3d2cc, 0x18dec, 0x1db00)

    def build(self):
        super().build()
        self.map(PROBE, PROBE, PAGE)
        require(self.snapshot() == self.maps, 'journal secondaire')

    init_sites = INIT_SITES
    run_platform = Init.run_platform

    def enable(self):
        # Init.initialize a déjà préparé la plateforme et vérifié CNTHCTL_EL2.
        self.configure_irq()
        self.watch_ids()
        self.deadlines = []
        self.arrive = None

    def start_register(self, vm, pc, size, word):
        super().start_register(vm, pc, size, word)
        if pc == HOST+0x18624:
            vm.reg_write(X0+9, self.hacr)

    def trace(self, vm, pc, size, user):
        off = pc-HOST
        require(vm.reg_read(PS) & 31 == 9, 'vecteur hors EL2')
        if off == SYNC:
            addr = vm.cpr_read(3, 4, 6, 0, 0)
            require(addr-self.gicc_base in (0, 4, 8, 12, 16), 'accès hors GICC')
            self.gicc.append(addr & 0xfff)
            return
        if off == 0x784c:
            if vm.cpr_read(*HCR) & 128:
                require((vm.cpr_read(3, 4, 12, 11, 7) >> 24) & 255 == self.vi_pmr,
                        'VI malgré le masque PMR')
                self.steps.append('VI')
            return
        require(off not in (self.panic, 0x18dec, 0x1db00), 'sortie EL2 inattendue')
        if off == self.fiq:
            require(vm.cpr_read(*CTL) == 5, 'FIQ sans échéance CNTP')
            self.deadlines.append(vm.cpr_read(*CVAL))
        if off == self.iar:
            require(vm.cpr_read(*HCR) & 128, 'IAR sans VI')
            if self.arrive and self.iar not in self.steps:
                self.arrive(vm, 0)
        if off == self.eoi:
            self.steps.append(('EOI', vm.reg_read(X0)))
        else:
            self.steps.append(off)

    def verify_guest(self):
        super().verify_guest()
        require(self.id_reads == set(self.id_sites), 'lectures ID manquantes')
        self.check_psci(all_on=self.all_on, retired=self.retired)
        self.verify_timer()

    def verify_timer(self):
        deadlines = self.deadlines + [self.vm.cpr_read(*CVAL)]
        require(self.vm.cpr_read(*CTL) == 1 and
                all(0 < a < b for a, b in zip(deadlines, deadlines[1:])), 'réarmement Mu')


class TimerShell(base.Shell):
    init_lr, enable_vi, end = 0x4139c, 0x41410, PROBE+0x3c
    flags = ()
    guest_source = 'port/timer_guest.S'
    pmr_mask = 0xff
    delay_accesses = (4, 4, 4)
    use_gicc = True

    def __init__(self, stage, mode):
        super().__init__(stage, mode)
        self.deliver = mode in ('normal', 'delay')
        if not self.deliver:
            return
        require(len(SLOTS) == 12 and len(set(SLOTS)) == 12, 'topologie')
        self.code = assemble(*self.flags, source=self.guest_source)
        self.barrier = threading.Barrier(len(SLOTS), timeout=5)
        self.stage.arrive = self.arrive
        # Préparer les moteurs avant hv_start, hors du callback MMIO du primaire.
        self.cores = [self.prepare_secondary(slot) for slot in SLOTS[1:]]
        self.jobs = []

    def arrive(self, vm, slot):
        require(vm.cpr_read(*TPIDR) == slot and vm.cpr_read(*HCR) & 128, 'CPU ou VI')
        pending = [vm.cpr_read(*LR, i) for i in range(8)]
        require([v & 0xffff for v in pending if v >> 62 == 1] ==
                ([TIMER] if slot else [TIMER, self.stage.spi]), f'LR en attente CPU {slot}')
        # Aucun acquittement ne peut précéder la présence des douze PPI.
        self.barrier.wait()

    def acknowledge(self, vm, slot):
        self.arrive(vm, slot)
        return True

    def prepare_secondary(self, slot):
        vm = self.vm.shared_ram.core(self.stage)
        events = []

        def observe(vm, pc, size, data):
            if pc == self.end:
                vm.emu_stop()
                return
            if pc == HOST+self.stage.iar and not self.acknowledge(vm, slot):
                return
            events.append(vm.reg_read(X0) if pc == HOST+self.stage.eoi else pc)

        vm.cpr_write(*TPIDR, slot)
        vm.reg_write(arm.UC_ARM64_REG_SP, HOST+0xd00000+slot*0x4000)
        vm.cpr_write(3, 4, 12, 0, 0, base.VECTOR)
        call(vm, self.init_lr)  # hv_vgicv3_init_list_registers
        call(vm, self.enable_vi)  # hv_vgicv3_enable_virtual_interrupts
        vm.cpr_write(*VTCR, 0x4b594)
        vm.cpr_write(*VTTBR, POOL)
        vm.cpr_write(*CNTHCTL, self.stage.initial_cnthctl)
        vm.mem_map(PROBE, PAGE)
        vm.mem_write(PROBE, self.code)
        for pc in (HOST+self.stage.fiq, PROBE+0xa80, HOST+self.stage.iar, HOST+self.stage.eoi, self.end):
            vm.hook_add(uni.UC_HOOK_CODE, observe, begin=pc, end=pc)
        vm.reg_write(X0+6, 0xff-slot)
        vm.cpr_write(3, 4, 4, 0, 0, 0x3c5)
        vm.cpr_write(3, 4, 4, 0, 1, PROBE)
        vm.cpr_write(*HCR, self.stage.guest_hcr)
        TICKS(vm._uch, 1)
        return vm, slot, events

    def secondary(self, vm, slot, events):
        try:
            self.barrier.wait()
            vm.emu_start(HOST+ERET, 0, count=100000, timeout=10000000)
            require(vm.reg_read(PC) == self.end and vm.reg_read(PS) & 31 == 5,
                    f'retour EL1 CPU {slot}')
            require(events == [HOST+self.stage.fiq, PROBE+0xa80, HOST+self.stage.iar, TIMER] and
                    vm.reg_read(X0+4) == TIMER and vm.reg_read(X0+5) == 1, 'séquence PPI')
            require(vm.reg_read(X0+7) == (0xff-slot) & self.pmr_mask, 'PMR partagé entre CPU')
            require(not vm.cpr_read(*HCR) & 128 and not vm.cpr_read(*CTL) and
                    not any(vm.cpr_read(*LR, i) for i in range(8)), 'état résiduel')
            return slot
        except Exception as exc:
            self.barrier.abort()
            raise RuntimeError(f'CPU {slot}, PC {vm.reg_read(PC):#x}, trajet {events[:10]}') from exc

    def source(self, vm):
        super().source(vm)
        require(self.enables == [True] and not self.jobs, 'second départ SMP')
        self.before = vm.cpr_read(*CVAL)
        require(vm.cpr_read(*CTL) == 1 and 0 < self.before <= vm.cpr_read(3, 3, 14, 0, 1),
                'échéance Mu absente')
        # Les onze secondaires sont déjà admis dans cette expérience.
        for slot in SLOTS[1:]:
            vm.mem_write(STARTED+slot, bytes([1]))
            vm.mem_write(GATES+4*slot, struct.pack('<I', 11))
        TICKS(vm._uch, 1)
        # La ligne AIC, le vecteur et les douze fenêtres sont prêts.
        # Un premier tour synchronise le départ, le second vérifie les IAR.
        self.jobs = [self.pool.submit(self.secondary, *core) for core in self.cores]
        self.barrier.wait()

    def run(self, entry):
        if self.deliver:
            with ThreadPoolExecutor(max_workers=11) as self.pool:
                try:
                    self.vm.emu_start(entry, 0, timeout=45000000)
                    require(self.tx.endswith(PROMPT),
                            f'arrêt primaire à {self.vm.reg_read(PC):#x}, trajet {self.stage.steps[:20]}')
                    require(tuple(job.result() for job in self.jobs) == SLOTS[1:], 'secondaires')
                except Exception:
                    self.barrier.abort()
                    raise
        else:
            if self.mode == 'periodic':
                TICKS(self.vm._uch, 2)
            self.vm.emu_start(entry, 0, timeout=45000000)
        self.verify_probe()
        steps = self.stage.steps
        expected = [START, self.stage.bind, ENTER]
        accesses = [8, 4, 0]
        if self.deliver:
            expected += [0x7500, self.stage.fiq]
            if self.mode == 'normal':
                expected += ['VI']
            else:
                accesses += self.delay_accesses
            expected += [0x7480, self.stage.irq, 'VI', 'EL1', self.stage.iar, ('EOI', TIMER),
                         'VI', 'EL1', self.stage.iar, ('EOI', self.stage.spi)]
            accesses += [12, 16]*2
            require(self.stage.deadlines == [self.before], 'mauvaise échéance')
        elif self.mode == 'periodic':
            expected += [0x7500, self.stage.fiq, 'VI', self.stage.iar, ('EOI', TIMER)]*2
            accesses += [12, 16]*2
            require(len(self.stage.deadlines) == 2, 'nombre de périodes')
        require(steps == expected, f'séquence primaire {steps[:30]}')
        require(self.stage.gicc == (accesses if self.use_gicc else []), 'séquence GICC')


class Serial:
    '''L’UART fournit des octets. Mu se réveille par le minuteur de son pilote.'''
    queue = Console.queue
    read = Console.read
    vector = base.Shell.vector

    def __init__(self, stage, ref, image):
        self.vm, self.stage = stage.vm, stage
        self.pending, self.consumed, self.tx = bytearray(), bytearray(), bytearray()
        self.vm.hook_add(uni.UC_HOOK_MEM_WRITE, self.write, begin=UART+32, end=UART+32)
        self.vm.hook_add(uni.UC_HOOK_MEM_READ, self.read, begin=UART+36, end=UART+36)

    @property
    def sent(self):
        return len(self.stage.deadlines)

    def write(self, vm, access, addr, size, value, user):
        self.tx.append(value & 255)
        require(len(self.tx) <= 1024*1024, 'trace série trop longue')
        if not self.tx.endswith(PROMPT):
            return
        if self.consumed:
            vm.emu_stop()
            return
        require(not self.pending and PASS not in self.tx, 'sonde prématurée')
        vector = vm.reg_read(arm.UC_ARM64_REG_VBAR_EL1)+0x280
        vm.hook_add(uni.UC_HOOK_CODE, self.vector, begin=vector, end=vector)
        self.queue(COMMAND+b'\r')
        TICKS(vm._uch, 128)

    def run(self, entry):
        self.vm.emu_start(entry, 0, timeout=45000000)
        require(self.consumed == COMMAND+b'\r' and self.tx.count(PROMPT) == 2 and
                self.tx.count(PASS) == 1 and self.tx.endswith(PROMPT), 'saisie ConIn')
        require(0 < self.sent <= 128 and self.stage.gicc == [8, 4, 0]+[12, 16]*self.sent,
                'accès GICC de la console')
        require(self.stage.steps == [START, BIND, ENTER]+
                [0x7500, FIQ, 'VI', 'EL1', IAR, ('EOI', TIMER)]*self.sent, 'séquence ConIn')


if __name__ == '__main__':
    signal.alarm(60)
    main(stage2=Timed, console_factory=Serial)
    signal.alarm(0)
    print('Minuteur autonome ConIn OK')
    for mode in ('periodic', 'delay', 'normal', 'absent'):
        signal.alarm(60)
        option = '--irq-delay' if mode == 'delay' else '--irq'
        main(stage2=Timed, probe_args=(option,), startup=COMMANDS, shared=Shared(),
             console_factory=lambda stage, ref, image: TimerShell(stage, mode))
        signal.alarm(0)
        print('Minuteur autonome', mode, 'OK')
