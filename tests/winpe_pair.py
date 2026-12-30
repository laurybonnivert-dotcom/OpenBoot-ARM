"""Ordonnancement alterné des moteurs WinPE partageant les pages invitées."""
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


class PendingIPI:
    """Suivre le bit IPI du CPU 2 sans modifier sa livraison par m1n1."""

    def __init__(self):
        self.waiting = None
        self.confirmed = 0
        self.longest = 0.0

    def observe(self, now, ack, pending):
        # Plusieurs envois peuvent partager le même bit. Si le compteur a
        # avancé et que le bit est encore haut, une nouvelle demande existe.
        if self.waiting is not None:
            start, before = self.waiting
            require(ack >= before, 'compteur IPI du CPU 2 en recul')
            require(now-start < 45, 'IPI du CPU 2 non confirmée depuis 45 s')
            if ack == before:
                require(pending, 'IPI du CPU 2 effacée sans acquittement')
                return
            self.confirmed += 1
            self.longest = max(self.longest, now-start)
            if self.confirmed == 1:
                print('IPI CPU 2 acquittée, compteur', before, '→', ack,
                      'attente résiduelle en ms', round(1000*(now-start), 2), flush=True)
            self.waiting = None
        if pending:
            if not self.confirmed:
                print('IPI CPU 2 en attente, compteur', ack, flush=True)
            self.waiting = now, ack

    def read(self, stage):
        handle = stage.vm._uch
        self.observe(time.monotonic(), COUNT(handle, 3), COUNT(handle, 4))


class Activity:
    """Suivre le minuteur de chaque CPU depuis la reprise du primaire."""

    def __init__(self, now, stages):
        self.stages = list(stages)
        self.ids = list(range(len(stages)))
        self.last = [s.eoir[18] for s in stages]
        self.changed = [now]*len(stages)
        self.advances = [0]*len(stages)
        self.ready = None
        self.command = None
        self.replies = 0

    def admit(self, now, stage, index):
        require(index not in self.ids and all(s is not stage for s in self.stages), 'moteur déjà suivi')
        self.ids.append(index)
        self.stages.append(stage)
        self.last.append(stage.eoir[18])
        self.changed.append(now)
        self.advances.append(0)

    def sample(self, now):
        for i, stage in enumerate(self.stages):
            count = stage.eoir[18]
            require(now-self.changed[i] < 45, f'CPU {self.ids[i]} sans progression vérifiée depuis 45 s')
            require(count >= self.last[i], f'compteur CNTV du CPU {self.ids[i]} en recul')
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
                require(delta > 0, f'CPU {self.ids[i]} inactif pendant la commande {session.done}')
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


def ipi_route(index, affinity):
    # T6040, quatre E puis les quatre premiers P. smp_send_ipi encode Aff1
    # au bit 16 et Aff0 au bit 0, sans reprendre Aff2 du MPIDR.
    expected = (0x10100 if index >= 4 else 0) | (index % 4)
    require(0 <= index < 8 and affinity == expected, 'affinité IPI inattendue')
    return (affinity & 0xff) | ((affinity & 0xff00) << 8)


def connect(primary, secondary, index):
    require(index in primary.cores and primary.cores[index].slot == index and
            primary.cores[index].stage is secondary and index not in primary.links,
            'affinités ou cible inattendues')
    routes = [ipi_route(i, primary.affinities[i]) for i in range(primary.engines)]
    vm, ap = primary.vm, secondary.vm
    for other, stage in primary.links.items():
        peer = stage.vm
        require(LINK(peer._uch, index, routes[index], ap._uch) and
                LINK(ap._uch, other, routes[other], peer._uch), 'liaisons IPI')
    if len(primary.links) == 1:
        vm.mem_write(FEATURES, struct.pack('<Q', CONFIG))
        vm.mem_write(CONFIG+13, bytes([1]))
    primary.links[index] = secondary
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
            raise ValueError(f'CPU {index}, MMIO refusé à {secondary.pending[1]:#x}')
        raise ValueError(f'CPU {index}, exception EL2 non traitée, classe {vm.cpr_read(3, 4, 5, 2, 0) >> 26:#x}')

    secondary.listen(0x1d654, rejected)


def run_group(primary, base, deadline, probes, finished):
    vms = [primary.vm]
    primary.activity = Activity(time.monotonic(), [primary])
    primary.ipi_watch = None

    def unmapped(vm, kind, address, size, value, index):
        print('Page physique absente, CPU', index, 'type', kind, 'page', hex(address >> 12),
              'taille', size, flush=True)
        return False

    def arm(stage, index):
        stage.vm.hook_add(uni.UC_HOOK_MEM_UNMAPPED, unmapped, index)
        stage.vm.ctl_flush_tb()

    def attach():
        secondary = primary.core.stage
        index = primary.core.cpu
        connect(primary, secondary, index)
        ap = secondary.vm
        for addr, callback in probes:
            ap.hook_add(uni.UC_HOOK_CODE, callback, begin=addr, end=addr)
        TICKS(ap._uch, max(1, int(deadline-time.monotonic()))*2048)
        arm(secondary, index)
        primary.activity.admit(time.monotonic(), secondary, index)
        vms.append(ap)

    def resume():
        if primary.usb and primary.keyboard.device.pending:
            primary.session.drain(time.monotonic(), primary.keyboard)
        if primary.ipi_watch is not None:
            primary.ipi_watch.read(primary.links[2])
        if primary.request and primary.returned:
            primary.finish_secondary()
            attach()

    arm(primary, 0)
    attach()

    def report(turns):
        for turns_cpu, (i, stage) in zip(turns, primary.links.items()):
            cpu = stage.vm
            pc = cpu.reg_read(PC)
            where = hex(pc-base) if base <= pc < base+0x2000000 else (
                'EL2+'+hex(pc-HOST) if HOST <= pc < HOST+0x80000 else 'autre')
            print('CPU', i, 'tours', turns_cpu, 'mode', cpu.reg_read(PS)&31, 'site', where,
                  'MMU', cpu.cpr_read(3, 0, 1, 0, 0)&1, 'EOIR', dict(stage.eoir),
                  'IPI', [COUNT(cpu._uch, j) for j in range(5)], 'MMIO', stage.resumed, flush=True)

    def sample(turns):
        primary.activity.sample(time.monotonic())
        report(turns)

    primary.turns = alternate(vms, deadline, finished, sample, report, resume)


def verify_group(primary):
    stages = primary.activity.stages
    require(len(stages) == primary.engines == len(primary.turns) and
            primary.online == (1 << primary.engines)-1, 'admission incomplète')
    primary.activity.sample(time.monotonic())
    require(all(primary.activity.advances), 'progression CNTV absente')
    require(all(primary.turns) and all(s.eoir[18] >= 2 for s in stages), 'minuteur secondaire non confirmé')
    require(all(not COUNT(s.vm._uch, 1) for s in stages), 'IPI perdue')
    if primary.ipi_watch is not None:
        watch = primary.ipi_watch
        watch.read(primary.links[2])
        require(watch.confirmed, 'aucune attente IPI du CPU 2 suivie jusqu’au retour')
        print('IPI CPU 2, attentes confirmées', watch.confirmed, 'maximum observé en ms',
              round(watch.longest*1000, 2), 'en attente à l’arrêt', watch.waiting is not None)


def refresh(vm):
    # Le TLB d’un autre moteur Unicorn ne reçoit pas les TLBI diffusés.
    vm.ctl(uni.UC_CTL_TLB_FLUSH, uni.UC_CTL_IO_WRITE)


def quantum_us(active):
    # Conserver le budget indicatif d’un tour à quatre moteurs après
    # l’admission des premières cibles P. L’horloge de l’invité reste libre.
    require(1 <= active <= 8, 'nombre de moteurs actifs inattendu')
    return min(2200, 8800//active)


def alternate(vms, deadline, finished, sample, report=None, resume=None):
    from unicorn.unicorn_py3.unicorn import uclib
    quantum = uclib.uc_ob_slice
    quantum.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    quantum.restype = None
    turns = [0]*len(vms)
    next_report = time.monotonic()+2
    try:
        while not finished():
            start = time.monotonic()
            duration = quantum_us(len(vms))
            for i in (*range(1, len(vms)), 0):
                if finished():
                    break
                now = time.monotonic()
                require(now < deadline, 'délai des CPU atteint')
                if now >= next_report:
                    sample(turns)
                    next_report = now+15
                vm = vms[i]
                refresh(vm)
                quantum(vm._uch, duration)
                try:
                    vm.emu_start(vm.reg_read(PC), 0)
                finally:
                    quantum(vm._uch, 0)
                turns[i] += 1
                if i == 0 and resume is not None and not finished():
                    # Le primaire vient de céder la main. Le nouveau moteur
                    # ne sera exécuté qu'au prochain tour complet.
                    resume()
                    if len(vms) > len(turns):
                        turns.extend([0]*(len(vms)-len(turns)))
            if time.monotonic()-start < .0002:
                # Attentes WFI courtes, céder du temps à l’hôte.
                time.sleep(.0001)
    finally:
        if report is not None:
            report(turns)
    return turns
