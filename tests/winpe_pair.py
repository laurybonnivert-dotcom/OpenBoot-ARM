"""Ordonnancement alterné de deux moteurs WinPE partageant les pages invitées."""
from collections import Counter
import ctypes
import struct
import time

from mu_boot import require, uni
from mu_console import PC, PS
from mu_handoff import HOST
from mu_sync import VPIDR, GUEST_MIDR
from test_hv_timer import TICKS, SYNC
from test_psci_gic import CONFIG
from test_window_ipi import FEATURES, LINK, COUNT
from winpe_smp import RETURN


class Activity:
    """Suivre le minuteur de chaque CPU depuis la reprise du primaire."""

    def __init__(self, now, stages):
        self.stages = stages
        self.last = [s.eoir[18] for s in stages]
        self.changed = [now, now]
        self.advances = [0, 0]
        self.ready = None
        self.command = None
        self.replies = 0

    def sample(self, now):
        for i, stage in enumerate(self.stages):
            count = stage.eoir[18]
            require(now-self.changed[i] < 45, f'CPU {i} sans progression vérifiée depuis 45 s')
            require(count >= self.last[i], f'compteur CNTV du CPU {i} en recul')
            if count > self.last[i]:
                self.last[i] = count
                self.changed[i] = now
                self.advances[i] += 1

    def usb_step(self, now, session, keyboard, cpu):
        """Mesurer la pause et la frappe séparément, même si deux lignes sont en file."""
        if self.ready is None:
            self.ready = now
        finished = session.step(now, keyboard, cpu)
        if session.done != self.replies:
            require(self.command is not None and session.done == self.replies+1,
                    'réponse USB sans début de commande')
            start, timers, irq, reports = self.command
            ticks = [s.eoir[18]-old for s, old in zip(self.stages, timers)]
            for i, delta in enumerate(ticks):
                require(delta > 0, f'CPU {i} inactif pendant la commande {session.done}')
            interrupts = self.stages[0].eoir[857]-irq
            device = keyboard.device
            count = len(device.delivered)-reports
            require(interrupts > 0 and count > 0 and device.delivered == session.expected
                    and not any(device.current), 'transfert USB incomplet à la réponse')
            print(f'Commande {session.done} en {now-start:.1f} s, PPI 18 par CPU', ticks,
                  'SPI 857', interrupts, 'rapports', count, flush=True)
            self.replies = session.done
            self.command = None
            self.ready = now
        if session.phase != 'invite' and self.command is None:
            print(f'Attente avant commande {self.replies+1} de {now-self.ready:.1f} s', flush=True)
            self.command = (now, [s.eoir[18] for s in self.stages],
                            self.stages[0].eoir[857], len(keyboard.device.delivered))
        if finished:
            require(self.command is None and self.replies > 0, 'fin USB prématurée')
        return finished


def connect(primary, secondary):
    # CPU 0 et 1 de la première grappe du profil J614s.
    require(primary.affinities[:2] == [0, 1], 'affinités inattendues')
    vm, ap = primary.vm, secondary.vm
    require(LINK(vm._uch, 1, 1, ap._uch) and LINK(ap._uch, 0, 0, vm._uch), 'liaisons IPI')
    vm.mem_write(FEATURES, struct.pack('<Q', CONFIG))
    vm.mem_write(CONFIG+13, b'\1')
    ap.cpr_write(*VPIDR, GUEST_MIDR)
    if primary.usb:
        from mu_xhci import BASE
        from test_hv_irq import MMIO
        bus = primary.bus
        ap.mem_unmap(MMIO, 0x4000)
        ap.mmio_map(MMIO, 0x4000, bus.ack, None, bus.mask, None)
        hc = primary.keyboard
        ap.mmio_map(BASE, 0x100000, hc.read, None, hc.write, None)
    secondary.running = True
    secondary.returned = True
    secondary.shadow = {}
    secondary.steps = []
    secondary.mmio = Counter()
    secondary.syndromes = Counter()
    secondary.timers = Counter()
    secondary.eoir = Counter()
    secondary.smc = Counter()
    secondary.idle = secondary.pending = None
    secondary.resumed = secondary.wakes = 0
    for offset, op in secondary.aliases:
        secondary.listen(offset, secondary.read_alias, op)
    for offset in secondary.fiq_regs:
        op, = struct.unpack_from('<I', secondary.text, offset)
        secondary.listen(offset, secondary.apple, op)
    for offset in (SYNC, secondary.fiq, secondary.eoi, secondary.panic, 0x784c, 0x1db00):
        secondary.listen(offset, secondary.trace)
    secondary.listen(RETURN-HOST, secondary.returning)

    def rejected(vm, pc, size, data):
        if secondary.pending is not None:
            raise ValueError(f'CPU 1, MMIO refusé à {secondary.pending[1]:#x}')
        raise ValueError(f'CPU 1, exception EL2 non traitée, classe {vm.cpr_read(3, 4, 5, 2, 0) >> 26:#x}')

    secondary.listen(0x1d654, rejected)


def run_pair(primary, base, deadline, probes, finished):
    secondary = primary.core.stage
    connect(primary, secondary)
    stages = (primary, secondary)
    ap = secondary.vm
    for addr, callback in probes:
        ap.hook_add(uni.UC_HOOK_CODE, callback, begin=addr, end=addr)
    TICKS(ap._uch, max(1, int(deadline-time.monotonic()))*2048)
    def unmapped(vm, kind, address, size, value, index):
        print('Page physique absente, CPU', index, 'type', kind, 'page', hex(address >> 12),
              'taille', size, flush=True)
        return False

    for index, stage in enumerate(stages):
        stage.vm.hook_add(uni.UC_HOOK_MEM_UNMAPPED, unmapped, index)
        stage.vm.ctl_flush_tb()

    primary.activity = Activity(time.monotonic(), stages)

    def report(turns):
        for i, stage in enumerate(stages):
            cpu = stage.vm
            pc = cpu.reg_read(PC)
            where = hex(pc-base) if base <= pc < base+0x2000000 else (
                'EL2+'+hex(pc-HOST) if HOST <= pc < HOST+0x80000 else 'autre')
            print('CPU', i, 'tours', turns[i], 'mode', cpu.reg_read(PS)&31, 'site', where,
                  'MMU', cpu.cpr_read(3, 0, 1, 0, 0)&1, 'EOIR', dict(stage.eoir),
                  'IPI', [COUNT(cpu._uch, j) for j in range(5)], 'MMIO', stage.resumed, flush=True)

    def sample(turns):
        primary.activity.sample(time.monotonic())
        report(turns)

    turns = alternate((primary.vm, ap), deadline, finished, sample, report)
    primary.turns = turns


def verify_pair(primary):
    secondary = primary.core.stage
    primary.activity.sample(time.monotonic())
    require(all(primary.activity.advances), 'progression CNTV absente')
    require(all(primary.turns) and secondary.eoir[18] >= 2, 'minuteur secondaire non confirmé')
    require(all(not COUNT(s.vm._uch, 1) for s in (primary, secondary)), 'IPI perdue')


def refresh(vm):
    # Le TLB d’un autre moteur Unicorn ne reçoit pas les TLBI diffusés.
    vm.ctl(uni.UC_CTL_TLB_FLUSH, uni.UC_CTL_IO_WRITE)


def alternate(vms, deadline, finished, sample, report=None):
    from unicorn.unicorn_py3.unicorn import uclib
    quantum = uclib.uc_ob_slice
    quantum.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    quantum.restype = None
    turns = [0, 0]
    next_report = time.monotonic()+2
    try:
        while not finished():
            start = time.monotonic()
            for i in (1, 0):
                if finished():
                    break
                now = time.monotonic()
                require(now < deadline, 'délai des deux CPU atteint')
                if now >= next_report:
                    sample(turns)
                    next_report = now+15
                vm = vms[i]
                refresh(vm)
                quantum(vm._uch, 2200)
                try:
                    vm.emu_start(vm.reg_read(PC), 0)
                finally:
                    quantum(vm._uch, 0)
                turns[i] += 1
            if time.monotonic()-start < .0002:
                # Deux attentes WFI courtes, céder du temps à l’hôte.
                time.sleep(.0001)
    finally:
        if report is not None:
            report(turns)
    return turns
