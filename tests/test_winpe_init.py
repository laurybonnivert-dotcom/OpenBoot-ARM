"""Initialisation NT en émulation, après ExitBootServices et l'entrée du noyau."""
import argparse
import hashlib
from collections import Counter
from dataclasses import replace
import os
from pathlib import Path
import re
import resource
import signal
import struct
import sys
import tempfile
import threading
import time

import test_mu_efi as e
from mu_boot import DISK, END, arm, map_ram, require, save_frame, uni
from mu_console import PC, PS
from mu_handoff import HOST
from mu_start import X0
from mu_volume import GIC42, checksum
from test_psci_timer import run_bounded
from winpe_terminal import CHOICES, Terminal, attach
from winpe_console import FRAME_BYTES, SHELLS, LabStop, PromptWatch, prompt_line

CPTR_EL3 = (3, 6, 1, 1, 2)
ELR_EL2 = (3, 4, 4, 0, 1)
FAR_EL2 = (3, 4, 6, 0, 0)
HPFAR_EL2 = (3, 4, 6, 0, 4)
DIST, REDIST, ITS = GIC42
ENTRY_RVA = 0xa5f7a0
BUGCHECK_RVA = 0x25d0f0
HALT_RVA = 0x452f20
BUGCHECK2_RVA = 0x25c400
VI = 1 << 7
CONSOLE_SECONDS = 1300
KEYS_SECONDS = 1500
QUAD_SECONDS = 4200
SMP_DRIVERS_SECONDS = 360
OCTA_PHASE1_SECONDS = 720
OCTA_DRIVERS_SECONDS = 960


def pending_timer(expected, hcr, lrs, ctl, pmr):
    """Seule la PPI de Mu en attente justifie de différer le contrôle."""
    if hcr == expected:
        return False
    pending = [lr for lr in lrs if lr >> 62]
    require(not expected & VI and hcr == (expected | VI) and len(pending) == 1
            and pending[0] >> 62 == 1 and pending[0] & 0xffffffff == e.timer.TIMER
            and (pending[0] >> 48 & 255) < pmr and ctl == 7,
            f'HCR_EL2 {hcr:#x} attendu {expected:#x}, PPI Mu incohérente')
    return True


def fault_ipa(esr, far, hpfar):
    # Translation fault d'étage 2, syndrome valide, hors parcours des tables EL1.
    require(esr >> 26 == 0x24 and esr & (1 << 24) and 4 <= esr & 63 <= 7
            and not esr & ((1 << 10) | (1 << 8) | (1 << 7)), 'faute MMIO inconnue')
    return ((hpfar >> 4 & 0xffffffffff) << 12) | (far & 4095)


def without_xhc1(data):
    """Le banc WinPE ne fournit ni DWC3 ni interruption USB 857."""
    require(hashlib.sha256(data).hexdigest() ==
            'e248059bcdc869d2a28ac2a980e2d7ccc95ccb3b835122b716d645baa631c1d6',
            'DSDT Mu 42 bits inconnue')
    # DeviceOp XHC1, PkgLength 0x68 incluant les deux octets de longueur.
    start = data.index(b'XHC1')-4
    end = start+2+0x68
    require(data[start:start+4] == bytes.fromhex('5b824806') and
            data[end-10:end] == bytes.fromhex('14095f53544100a40a0f'), 'méthode XHC1._STA')
    dsdt = bytearray(data)
    dsdt[end-1] = 0
    return checksum(dsdt)


def single_cpu(data):
    return enabled_cpus(data, 1)


def enabled_cpus(data, count):
    require(count in (1, 2, 4, 8), 'nombre de moteurs non pris en charge')
    require(len(data) == 1064 and data[:4] == b'APIC' and sum(data) % 256 == 0, 'MADT')
    madt = bytearray(data)
    for i in range(12):
        start = 44+80*i
        require(madt[start:start+2] == bytes((11, 80)) and
                struct.unpack_from('<III', madt, start+4) == (i, i, 1), 'GICC inattendu')
        if i >= count:
            madt[start+12] = 0
    return checksum(madt)


def read_kernel(vm, address, length):
    require(0 < length <= 512 and 0xffff800000000000 <= address <= (1 << 64)-length,
            'lecture hors noyau')
    data = bytearray()
    while length:
        chunk = min(length, 4096-(address & 4095))
        ipa = e.kernel_ipa(vm, address)
        data.extend(vm.mem_read(e.physical(ipa), chunk))
        address += chunk
        length -= chunk
    return data


def process_image(vm, process):
    # PsGetProcessImageFileName du noyau épinglé, nom ANSI sur 15 octets.
    try:
        raw = read_kernel(vm, process+0x328, 15)
        name = raw.partition(b'\0')[0]
        if re.fullmatch(rb'[A-Za-z0-9_.-]{1,15}', name):
            return name.decode('ascii')
    except (ValueError, uni.UcError):
        pass
    return None


def sac_status(service, status):
    if (service or '').casefold() != 'sacdrv':
        return None
    return {0: 'STATUS_SUCCESS', 0xc000025e: 'STATUS_PLUGPLAY_NO_DEVICE'}.get(
        status, f'NTSTATUS {status:#x}')


def service_name(vm, descriptor):
    # Premier argument du site PnpInitializeBootStartDriver de ce WIM.
    # Ne journaliser que le nom de service, jamais son chemin de registre.
    try:
        size, capacity, address = struct.unpack('<HH4xQ', read_kernel(vm, descriptor, 16))
        if not (0 < size <= min(capacity, 512)) or size % 2:
            return None
        name = read_kernel(vm, address, size).decode('utf-16-le').rsplit('\\', 1)[-1]
        return name if re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', name) else None
    except (ValueError, uni.UcError):
        return None


def winpe_site(pc):
    # Décalages des sondes entre les deux ELF épinglés multi et winpe.
    if pc in (0x23710, 0x23ab0):
        return pc+0x4c
    if 0x24570 <= pc < 0x41180:
        return pc-0x134
    if 0x41180 <= pc < 0x79e90:
        return pc-0x130
    return pc


class Kernel(e.Loader):
    profile = replace(e.Loader.profile, manifest='audit/t6040-winpe.sha256', begin=0x8fc88,
                      **{k: winpe_site(getattr(e.Loader.profile, k)) for k in
                         ('relocate', 'compute', 'snapshot', 'alloc', 'debug', 'kick')})
    init_sites = tuple(map(winpe_site, e.Loader.init_sites))
    trace_points = tuple(map(winpe_site, e.Loader.trace_points))
    bind, irq, fiq, iar, eoi, panic = map(winpe_site, (e.Loader.bind, e.Loader.irq, e.Loader.fiq,
                                                     e.Loader.iar, e.Loader.eoi, e.Loader.panic))
    trace_prefix = 'mu-winpe.'
    # hv_update_fiq suit aussi les chemins d’échéance et de réarmement
    # de CNTP/CNTV au retour de WFI. Même registre Apple que le profil Mu.
    fiq_regs = e.Loader.fiq_regs + (0x20ee8, 0x20ef0, 0x21010, 0x21018,
                                    0x211f4, 0x211fc, 0x21328, 0x21330)
    running = False
    all_described = False
    engines = 1
    multicore = False
    stop_at_return = False

    def execute_nt(self, base, seconds, probes, finished):
        run_bounded(self.vm, self.vm.reg_read(PC), seconds)

    usb = False

    def timer_pending(self):
        vm = self.vm
        return pending_timer(self.guest_hcr, vm.cpr_read(*e.timer.HCR),
                             [vm.cpr_read(*e.timer.LR, i) for i in range(8)],
                             vm.cpr_read(*e.timer.CTL), vm.cpr_read(3, 4, 12, 11, 7) >> 24 & 255)

    def verify_guest(self):
        if self.timer_pending():
            self.finish_timer()
        super().verify_guest()

    def finish_timer(self):
        # Une écriture UART peut terminer le relevé entre FIQ et IAR.
        # Laisser Mu servir l'IRQ. Aucune écriture dans HCR, CTL ou les LR.
        vm = self.vm
        start = len(self.steps)
        old = vm.cpr_read(*e.timer.CVAL)
        require(self.deadlines and old == self.deadlines[-1], 'échéance PPI sans FIQ')
        complete = False

        def observe(cpu, pc, size, user):
            nonlocal complete
            if len(self.steps) < start+2 or cpu.reg_read(PS) & 31 != 5:
                return
            if cpu.cpr_read(*e.timer.CTL) != 1 or cpu.cpr_read(*e.timer.CVAL) <= old:
                return
            if cpu.cpr_read(*e.timer.HCR) != self.guest_hcr:
                return
            complete = True
            cpu.emu_stop()

        hook = vm.hook_add(uni.UC_HOOK_BLOCK, observe)
        try:
            vm.ctl_flush_tb()
            run_bounded(vm, vm.reg_read(PC), 2)
        finally:
            vm.hook_del(hook)
            vm.ctl_flush_tb()
        require(complete and self.steps[start:start+2] == [self.iar, ('EOI', e.timer.TIMER)],
                f'reprise de la PPI Mu absente {self.steps[start:start+4]}')
        print('PPI 17 acquittée et réarmée par Mu avant contrôle HCR_EL2', flush=True)

    def configure_acpi(self, rsdp, expected):
        vm = self.vm
        xsdt = e.pointer(vm, rsdp+24)
        size = int.from_bytes(vm.mem_read(xsdt+4, 4), 'little')
        require(36 <= size <= 65536 and (size-36) % 8 == 0, 'taille XSDT')
        addresses = [e.pointer(vm, xsdt+i) for i in range(36, size, 8)]
        # La liste de référence ne contient que les tables vérifiées par live_tables.
        self.spcr = any(vm.mem_read(a, 4) == b'SPCR' for a in addresses)
        if self.all_described:
            return expected
        # Conserver les douze emplacements, n’activer que les moteurs présents.
        targets = [a for a in addresses if vm.mem_read(a, 4) == b'APIC']
        require(len(targets) == 1, 'MADT absente ou répétée')
        data = expected[b'APIC']
        require(vm.mem_read(targets[0], len(data)) == data, 'MADT initiale')
        active = enabled_cpus(data, self.engines)
        fadts = [a for a in addresses if vm.mem_read(a, 4) == b'FACP']
        require(len(fadts) == 1, 'FADT absente ou répétée')
        dsdt = e.pointer(vm, fadts[0]+140)
        original = bytes(vm.mem_read(dsdt, 1882))
        if self.usb:
            from winpe_usb import check_xhc1
            check_xhc1(original)
            adjusted = original
        else:
            adjusted = without_xhc1(original)
            vm.mem_write(dsdt, adjusted)
            print('DSDT en RAM émulée, XHC1 absent', flush=True)
        vm.mem_write(targets[0], active)
        print('MADT en RAM émulée, CPU actifs', list(range(self.engines)), flush=True)
        return {**expected, b'APIC': active, b'DSDT': adjusted}

    def build(self):
        require(os.environ.get('OB_UC_WINPE') == '1', 'moteur WinPE requis')
        super().build()
        vm = self.vm
        # Compléter la banque haute après le disque en RAM, sans alias bas.
        last = next(b for a, b, _ in vm.mem_regions() if a == DISK)
        require(e.BACKING >= END and last+1 < END-0x10000000, 'chevauchement RAM')
        map_ram(vm, last+1, END-0x10000000-(last+1))
        print('RAM haute du banc en Mio', (END-e.RAM) >> 20, flush=True)
        # Le modèle MAX annonce SVE. Suivre son PFR0 sans modifier celui de Windows.
        if vm.cpr_read(3, 0, 0, 4, 0) >> 32 & 15:
            vm.cpr_write(*CPTR_EL3, vm.cpr_read(*CPTR_EL3) | (1 << 8))
        self.mmio = Counter()
        self.syndromes = Counter()
        self.smc = Counter()
        self.timers = Counter()
        self.eoir = Counter()
        self.pending = None
        self.resumed = 0
        self.idle = None
        self.wakes = 0

    def trace(self, vm, pc, size, user):
        if self.running and pc == HOST+self.eoi:
            self.eoir[vm.reg_read(X0) & 0xffffff] += 1
        if self.running and pc == HOST+0x784c:
            if vm.cpr_read(*e.timer.HCR) & VI:
                pmr = (vm.cpr_read(3, 4, 12, 11, 7) >> 24) & 255
                lrs = [vm.cpr_read(*e.timer.LR, i) for i in range(8)]
                require(any(v >> 62 == 1 and (v >> 48 & 255) < pmr for v in lrs),
                        'VI sans interruption éligible sous le PMR de Windows')
            return
        if self.running and pc == HOST+self.fiq:
            ctl = [vm.cpr_read(3, 3, 14, k, 1) for k in (2, 3)]
            if 5 not in ctl and self.multicore:
                from test_window_ipi import COUNT
                require(COUNT(vm._uch, 4), 'FIQ sans IPI ni minuteur')
            else:
                require(5 in ctl, 'FIQ sans minuteur échu')
            self.timers[tuple(ctl)] += 1
            return
        if not self.running and pc == HOST+e.timer.SYNC:
            # Avec le GIC à un état, Mu programme aussi les routes de SPI.
            esr = vm.cpr_read(*e.icc.ESR)
            far = vm.cpr_read(*FAR_EL2)
            if esr >> 26 == 0x24 and DIST+0x6100 <= far < DIST+0x8000:
                require(fault_ipa(esr, far, vm.cpr_read(*HPFAR_EL2)) == far and
                        esr & 64 and esr >> 22 & 3 == 3 and not far & 7, 'IROUTER Mu')
                self.dist.append((far-DIST, True))
                return
        if not self.running or pc != HOST+e.timer.SYNC:
            return super().trace(vm, pc, size, user)
        require(vm.reg_read(PS) & 31 == 9, 'vecteur synchrone hors EL2h')
        esr = vm.cpr_read(*e.icc.ESR)
        ec = esr >> 26
        self.syndromes[ec] += 1
        if ec == 1:
            require(esr == 0x07e00000 and self.idle is None, 'piège WFx inattendu')
            self.idle = vm.cpr_read(*ELR_EL2)
            return
        if ec == 0x17:
            # X0 pointe sur le contexte sauvegardé à l'entrée de hv_exc_sync.
            fid = int.from_bytes(vm.mem_read(vm.reg_read(X0), 4), 'little')
            self.smc[fid] += 1
            return
        if ec == 0x18:
            return  # Les MSR sont gérés par m1n1.
        far = vm.cpr_read(*FAR_EL2)
        ipa = fault_ipa(esr, far, vm.cpr_read(*HPFAR_EL2))
        if far >= 0xffff000000000000:
            require(e.kernel_ipa(vm, far) == ipa, 'HPFAR en désaccord avec TTBR1')
        require(DIST <= ipa < DIST+0x10000 or REDIST <= ipa < REDIST+0x180000 or
                ITS <= ipa < ITS+0x10000, f'IPA hors du vGIC {ipa:#x}')
        if self.usb and self.multicore and ipa in (DIST+0x100+4*26, DIST+0x180+4*26,
                                               DIST+0x400+857, DIST+0x6000+8*857):
            if esr & 64 and self.eoir[18]:
                print('Écriture GICD USB', hex(ipa-DIST), 'CPU', vm.cpr_read(3, 4, 13, 0, 2),
                      flush=True)
        self.mmio[ipa, bool(esr & 64), 1 << (esr >> 22 & 3)] += 1
        self.pending = (vm.cpr_read(*ELR_EL2), ipa)

    def returning(self, vm, pc, size, user):
        if self.idle is not None:
            require(vm.reg_read(PS) & 31 == 9 and vm.cpr_read(*ELR_EL2) == self.idle+4,
                    'reprise WFI incorrecte')
            self.idle = None
            self.wakes += 1
            if self.wakes == 1:
                print('Première reprise WFI par m1n1', flush=True)
        if self.pending is not None:
            origin, ipa = self.pending
            require(vm.reg_read(PS) & 31 == 9 and vm.cpr_read(*ELR_EL2) == origin+4,
                    f'reprise MMIO incorrecte pour {ipa:#x}')
            self.pending = None
            self.resumed += 1
        if self.stop_at_return:
            vm.emu_stop()

    def finish_primary_trap(self):
        # Un secondaire a atteint la sonde alors que le CPU 0 était en EL2.
        # Laisser m1n1 revenir au site ERET sans exécuter d’autre code NT.
        if self.idle is None and self.pending is None:
            return
        vm = self.vm
        require(vm.reg_read(PS) & 31 == 9, 'piège final hors EL2')
        self.stop_at_return = True
        deadline = time.monotonic()+2
        try:
            while self.idle is not None or self.pending is not None:
                remaining = deadline-time.monotonic()
                require(remaining > 0 and not self.interrupted(), 'attente finale EL2 interrompue')
                run_bounded(vm, vm.reg_read(PC), remaining)
                if self.idle is not None or self.pending is not None:
                    # WFI cède le fil et reprend au même PC en mode multicœur.
                    require(vm.reg_read(PS) & 31 == 9 and self.idle is not None and
                            vm.mem_read(vm.reg_read(PC), 4) == struct.pack('<I', 0xd503207f),
                            'arrêt final inattendu hors WFI')
                    time.sleep(.0001)
        finally:
            self.stop_at_return = False
        require(vm.reg_read(PC) == HOST+0x78a0 and self.idle is None and self.pending is None,
                'retour final du primaire incomplet')
        print('CPU 0, dernier piège repris au site ERET', flush=True)

    def initialize_nt(self, extended=False, *, phase1=False, drivers=False,
                      storage=False, user_mode=False, keys=False, terminal=None, seconds=45):
        vm = self.vm
        base = vm.reg_read(PC)-ENTRY_RVA
        self.running = True
        # Une fenêtre distincte pour NT. Les échéances du chargeur ne doivent
        # pas épuiser le budget d'interruptions de l'horloge de Windows.
        e.timer.TICKS(vm._uch, seconds*2048)
        hal = []
        clock = []
        pages = []
        exceptions = Counter()
        progress = []
        events = Counter()
        statuses = Counter()
        calls = {}
        sac = []
        loaded = set()
        storage_services = {'Ramdisk', 'disk', 'volume', 'partmgr'}
        observe_drivers = extended or drivers or storage or user_mode
        io_returns = []
        prompt = PromptWatch()
        started = time.monotonic()
        stop = []
        signals = []
        # Ces RVA sont propres au noyau du WIM contrôlé dans test_mu_efi.
        def bugcheck(cpu, pc, size, user):
            if pc == base+HALT_RVA:
                stop.append('arrêt du noyau')
            else:
                code = cpu.reg_read(X0)
                lr = cpu.reg_read(arm.UC_ARM64_REG_LR)
                stop.append(f'arrêt NT {code:#x}, appelant {lr-base:#x}')
                if code == 0xa:
                    fault, level, access, ip = [cpu.reg_read(X0+i) for i in range(1, 5)]
                    print('Accès NT, CPU', int(cpu is not vm), 'IRQL', level, 'type', access,
                          'page', hex(fault >> 12), 'instruction relative', hex(ip-base), flush=True)
                if code == 0xa0 and cpu.reg_read(X0+1) == 0xbeef:
                    stop.append(f'PSCI {cpu.reg_read(X0+3):#x}, réponse {cpu.reg_read(X0+4):#x}')
            print('Arrêt détecté', *stop, flush=True)
            cpu.emu_stop()

        def breakpoint(cpu, pc, size, user):
            # KeBugCheck2 peut passer par un BRK avant un deuxième bugcheck.
            data = [e.pointer(cpu, e.kernel_ipa(cpu, base+0xdba5e0+8*i)) for i in range(2)]
            if data[0]:
                print(f'KiBugCheckData {data[0]:#x}, paramètre 1 {data[1]:#x}', flush=True)

        def failed(cpu, pc, size, user):
            if self.pending:
                stop.append(f'accès MMIO non traité à {self.pending[1]:#x}')
                cpu.emu_stop()

        def vector(cpu, pc, size, user):
            if pc == cpu.cpr_read(3, 0, 12, 0, 0):
                exceptions[cpu.cpr_read(3, 0, 5, 2, 0)] += 1

        def done(cpu, pc, size, user):
            status = cpu.reg_read(X0) & 0xffffffff
            hal.append(status)
            print(f'HalpGic3InitializeIoUnit a renvoyé {status:#x}', flush=True)
            if status:
                cpu.emu_stop()

        def clock_return(cpu, pc, size, user):
            clock.append(pc-base)
            print('Retour de HalpTimerInitializeClock', flush=True)

        def page_return(cpu, pc, size, user):
            if len(pages) != 1:
                return
            pages.append(pc-base)
            print('Retour de MiZeroPhysicalPage', flush=True)
            if not (observe_drivers or phase1 or self.engines > 1):
                cpu.emu_stop()

        def zero(cpu, pc, size, user):
            if clock and not pages:
                lr = cpu.reg_read(arm.UC_ARM64_REG_LR)
                require(base <= lr < base+0x1249000, 'appelant mémoire inconnu')
                listen(lr, page_return)
                pages.append(pc-base)

        def enter(cpu, pc, size, user):
            lr = cpu.reg_read(arm.UC_ARM64_REG_LR)
            require(base <= lr < base+0x1249000, 'appelant HAL inconnu')
            listen(lr, done if pc == base+0x47b9b0 else clock_return)

        probes = []

        def listen(addr, callback):
            if self.multicore and addr >= base:
                probes.append((addr, callback))
            signals.append(vm.hook_add(uni.UC_HOOK_CODE, callback, begin=addr, end=addr))

        listen(HOST+0x78a0, self.returning)
        listen(HOST+0x1d654, failed)
        listen(base+0x604800, vector)
        listen(base+0x47b9b0, enter)
        listen(base+0x4555c0, enter)
        listen(base+0x3ed568, zero)
        listen(base+0x201370, breakpoint)

        def check_storage():
            require('IopInitializeBootDrivers' in progress and storage_services <= loaded
                    and statuses['IopInitializeBootDrivers', 0] == 1
                    and events['CNTV_CVAL'] > 3 and not calls, 'chargement du stockage incomplet')
            print('Retours nuls de', ', '.join(sorted(storage_services)))

        def check_user():
            require(events['stockage vérifié'], 'stockage non vérifié')
            require(io_returns == [('IopInitializeBootDrivers', 0), ('IopInitializeSystemDrivers', 0),
                                   ('IoInitSystem', 0)], f'initialisation E/S incomplète {io_returns}')
            require(events['smss.exe'] and events['SVC EL0'], 'entrée en mode utilisateur absente')
            print('Pilotes système, IoInitSystem, insertion de smss.exe et appel depuis EL0 observés')

        def milestone(cpu, pc, size, user):
            name = names[pc-base]
            if name in progress:
                return
            progress.append(name)
            if self.engines == 8:
                print(name, f'(+{time.monotonic()-started:.1f} s depuis NT)', flush=True)
            else:
                print(name, flush=True)
            if self.engines == 4 and extended and name == 'IoInitSystem':
                from winpe_pair import PendingIPI
                require(set(self.links) == {0, 1, 2, 3}, 'grappe incomplète à IoInitSystem')
                self.ipi_watch = PendingIPI()
                self.ipi_watch.read(self.links[2])
                print('IPI CPU 2 à IoInitSystem, bit en attente',
                      self.ipi_watch.waiting is not None, flush=True)
            if phase1 and name == 'IoInitSystem':
                cpu.emu_stop()

        names = {0x647430: 'Phase1Initialization', 0xb0e888: 'KeStartAllProcessors',
                 0xaf2928: 'retour de KeStartAllProcessors', 0xb00a40: 'IoInitSystem',
                 0xb04620: 'IopInitializeBootDrivers', 0xb05f30: 'IopInitializeSystemDrivers',
                 0x9cf82c: 'retour de MiZeroPageCalibrate',
                 0x8ba790: 'NtCreateUserProcess', 0x604c00: 'KiUserExceptionHandler'}
        for offset in names:
            listen(base+offset, milestone)
        if observe_drivers:
            def process(cpu, pc, size, user):
                events['PspInsertProcess'] += 1
                name = process_image(cpu, cpu.reg_read(X0))
                console_program = prompt.process(name)
                if name == 'smss.exe' and 'NtCreateUserProcess' in progress:
                    events['smss.exe'] += 1
                probe = keys and (name or '').lower() == 'obkeys.exe'
                if probe:
                    events['OBKEYS.EXE'] += 1
                    if terminal is not None and events['OBKEYS.EXE'] == 1:
                        print('Console prête après contrôle de l’invite. Choix possibles', flush=True)
                        print(CHOICES, flush=True)
                        signals.append(attach(cpu, terminal, uni, arm))
                if events['PspInsertProcess'] <= 32 or console_program or probe:
                    print('PspInsertProcess', name or 'inconnu',
                          f'(+{time.monotonic()-started:.1f} s depuis NT)', flush=True)

            def user_vector(cpu, pc, size, user):
                if (pc != cpu.cpr_read(3, 0, 12, 0, 0)+0x400 or
                        cpu.cpr_read(3, 0, 4, 0, 0) & 31):
                    return
                ec = cpu.cpr_read(3, 0, 5, 2, 0) >> 26
                if ec == 0x15:
                    events['SVC EL0'] += 1
                    if events['SVC EL0'] == 1:
                        print('Premier appel système SVC depuis EL0', flush=True)
                    if events['smss.exe'] and not events['EL0 vérifié']:
                        check_user()
                        events['EL0 vérifié'] = 1
                        if user_mode:
                            cpu.emu_stop()

            listen(base+0x8c1790, process)
            listen(base+0x604c00, user_vector)
            if keys:
                def exit_probe(cpu, pc, size, user):
                    # NtTerminateProcess, W1 = ExitStatus sur le noyau épinglé.
                    status = cpu.reg_read(arm.UC_ARM64_REG_X1) & 0xffffffff
                    if events['OBKEYS.EXE'] and status & 0xffffff00 == 0x4f424b00:
                        events['résultat clavier'] = status
                        init = {0: 'nul', 1: 'non nul'}.get((status >> 4) & 15, 'inconnu')
                        print(f'Retour de wpeinit {init}, sortie de la sonde clavier {status:#x}',
                              flush=True)
                        cpu.emu_stop()

                listen(base+0x8d0090, exit_probe)
            # L'horloge et les pilotes peuvent se répéter. Éviter les traces par appel.
            observation = {0x212ecc: 'CNTV_CVAL', 0x46f3d8: 'CNTV_CTL',
                           0x2124c0: 'HalpTimerClockInterrupt',
                           0xb029a8: 'IopInitializeBuiltinDriver', 0x7fdb70: 'IopLoadDriver'}

            last_report = 0

            def inspect_prompt(cpu):
                nonlocal last_report
                now = time.monotonic()
                if (self.usb or prompt.programs == SHELLS) and now-last_report >= 60:
                    if self.usb:
                        self.usb_status()
                    last_report = now
                    print(f'Console à +{now-started:.1f} s depuis NT,',
                          events['SVC EL0'], 'SVC et', self.eoir[18], 'PPI 18 acquittées', flush=True)
                row = prompt.inspect(now, lambda: cpu.mem_read(e.FB, FRAME_BYTES))
                if row is not None:
                    events['invite visible'] = row
                    print('Deux observations de l’invite vide à la ligne de pixels', row,
                          f'(+{time.monotonic()-started:.1f} s depuis NT)', flush=True)
                    if not keys and not self.usb:
                        cpu.emu_stop()

            def count(cpu, pc, size, user):
                events[observation[pc-base]] += 1
                if (extended and cpu is vm and pc == base+0x212ecc and events['EL0 vérifié']
                        and not events['invite visible']):
                    inspect_prompt(cpu)
                if self.usb and cpu is vm and events['invite visible'] and pc == base+0x212ecc:
                    now = time.monotonic()
                    if self.multicore:
                        done = self.activity.usb_step(now, self.session, self.keyboard, cpu)
                    else:
                        done = self.session.step(now, self.keyboard, cpu)
                    if done:
                        cpu.emu_stop()
                if pc == base+0xb029a8 and cpu.reg_read(arm.UC_ARM64_REG_LR) == base+0xb0a260:
                    calls[cpu.reg_read(arm.UC_ARM64_REG_SP)] = service_name(cpu, cpu.reg_read(X0))

            def result(cpu, pc, size, user):
                name = returns[pc-base]
                status = cpu.reg_read(X0) & 0xffffffff
                statuses[name, status] += 1
                if name == 'pilote intégré':
                    service = calls.pop(cpu.reg_read(arm.UC_ARM64_REG_SP), None)
                    diagnostic = sac_status(service, status)
                    if diagnostic is not None:
                        sac.append(diagnostic)
                        print('sacdrv, retour du chargeur', diagnostic, 'SPCR annoncée', self.spcr,
                              f'(+{time.monotonic()-started:.1f} s depuis NT)', flush=True)
                    if service and not status:
                        loaded.add(service)
                    if status or service in storage_services or events['IopInitializeBuiltinDriver'] <= 12:
                        print('Service', service or 'inconnu', hex(status), flush=True)
                if name == 'IopInitializeBootDrivers' and (extended or storage or user_mode):
                    check_storage()
                    events['stockage vérifié'] = 1
                    if storage:
                        cpu.emu_stop()
                if drivers and name == 'pilote intégré' and statuses[name, 0] == 10:
                    cpu.emu_stop()
                if name != 'pilote intégré':
                    io_returns.append((name, status))
                    print(f'{name} a renvoyé {status:#x}', flush=True)

            # Instructions suivant les BL de ce WIM, résultat encore dans W0.
            returns = {0xb0a260: 'pilote intégré', 0xb0184c: 'IopInitializeBootDrivers',
                       0xb00a74: 'IopInitializeSystemDrivers', 0x647474: 'IoInitSystem'}
            for offset in returns:
                listen(base+offset, result)
            for offset in observation:
                listen(base+offset, count)
        listen(base+BUGCHECK_RVA, bugcheck)
        listen(base+BUGCHECK2_RVA, bugcheck)
        listen(base+HALT_RVA, bugcheck)
        try:
            def finished():
                return (stop or self.interrupted() or
                        (phase1 and 'IoInitSystem' in progress) or
                        (drivers and statuses['pilote intégré', 0] == 10) or
                        (self.session.verified if self.usb else events['invite visible']))

            self.execute_nt(base, seconds, probes, finished)
            if self.multicore and (drivers or phase1) and not stop and not self.interrupted():
                self.finish_primary_trap()
        finally:
            if self.usb:
                self.usb_status()
            if extended:
                print('Programmes de console observés', sorted(prompt.programs),
                      'dernière position candidate', prompt.candidate, flush=True)
            if sac:
                print('sacdrv, statuts', sac, 'stockage vérifié', bool(events['stockage vérifié']),
                      'EL0 vérifié', bool(events['EL0 vérifié']),
                      'invite observée', bool(events['invite visible']), flush=True)
            if statuses:
                print('Retours NT', {f'{name} {code:#x}': n for (name, code), n in
                                     statuses.most_common(16)}, flush=True)
            if events:
                print('Passages aux sites NT', dict(events), flush=True)
            ctl = vm.cpr_read(3, 3, 14, 3, 1)
            due = vm.cpr_read(3, 3, 14, 3, 2) <= vm.cpr_read(3, 3, 14, 0, 2)
            print(f'CNTV_CTL {ctl:#x}, seuil atteint {due}', flush=True)
            print('FIQ (CNTP, CNTV)', dict(self.timers), 'EOIR', dict(self.eoir),
                  'PC relatif', hex(vm.reg_read(PC)-base), flush=True)
            print('Appels SMC', {hex(k): n for k, n in self.smc.items()}, flush=True)
            print('Exceptions EL2', dict(self.syndromes), 'reprises MMIO', self.resumed,
                  'reprises WFI', self.wakes,
                  'syndromes EL1', {hex(k): n for k, n in exceptions.most_common(8)}, flush=True)
            for hook in signals:
                vm.hook_del(hook)
        require(not stop, str(stop))
        if self.multicore and not self.interrupted():
            from winpe_pair import verify_group
            if self.engines == 4 and extended:
                require(self.ipi_watch is not None and events['stockage vérifié']
                        and events['EL0 vérifié'], 'parcours NT à quatre CPU incomplet')
            verify_group(self)
        require(hal == [0], f'initialisation du distributeur incomplète {hal}')
        require(self.idle is None and self.wakes == self.syndromes[1], 'WFI sans reprise')
        require(self.pending is None and self.resumed == sum(self.mmio.values()), 'MMIO sans reprise')
        for ipa, width in [(DIST+0xffe8, 4), (DIST+4, 4), (REDIST+8, 8), (ITS, 4)]:
            require(self.mmio[ipa, False, width], f'lecture GIC absente à {ipa:#x}')
        for i in range(8):
            require(self.mmio[ITS+0x100+8*i, False, 8], f'GITS_BASER{i} absent')
        require(any(v == 5 for p, v in self.timers) and self.eoir[18], 'PPI 18 non acquittée')
        require(clock and len(pages) >= 2, 'initialisation mémoire non observée')
        if self.engines > 1:
            require(progress[:2] == ['Phase1Initialization', 'KeStartAllProcessors'] and
                    self.smc[0xc4000003] == self.engines-1 and not self.smc[0x84000003],
                    'démarrage du secondaire non observé')
        if phase1 or drivers or storage or user_mode or self.multicore:
            require(self.eoir[18] > 3, 'réarmement de CNTV interrompu')
            required = ['Phase1Initialization', 'KeStartAllProcessors',
                        'retour de KeStartAllProcessors', 'IoInitSystem']
            require([v for v in progress if v in required] == required, 'phase 1 incomplète')
            if self.multicore:
                print(self.engines, 'CPU, retour de KeStartAllProcessors et entrée dans IoInitSystem')
            else:
                require(not (self.smc[0xc4000003] or self.smc[0x84000003]), 'CPU_ON en mode monocœur')
                print('Phase 1 sur le primaire, retour de KeStartAllProcessors sans CPU_ON, entrée dans IoInitSystem')
        if storage or user_mode:
            require(events['stockage vérifié'], 'étape de stockage absente')
        if user_mode:
            require(events['EL0 vérifié'], 'étape utilisateur absente')
        if drivers:
            require('IopInitializeBootDrivers' in progress and statuses['pilote intégré', 0] == 10
                    and events['IopInitializeBuiltinDriver'] >= 10, 'retours pilotes absents')
            require(events['CNTV_CVAL'] > 3, 'réarmements CNTV manquants')
            print('Dix retours nuls de IopInitializeBuiltinDriver observés')
        if keys:
            require(events['EL0 vérifié'] and prompt.programs == SHELLS and
                    events['OBKEYS.EXE'] == 1 and events['résultat clavier'] == 0x4f424b00,
                    'échec du clavier de console Windows PE')
            if terminal is not None:
                require(terminal.verified(), 'session WinPE incomplète')
                print(f'Console WinPE, {terminal.done} commandes vérifiées dans la même session, '
                      f'{terminal.rows} lignes de réponse et {terminal.scrolled} lignes de défilement')
            else:
                print('Console WinPE, écho de ver, version 10.0.26100 et nouvelle invite vérifiés')
        elif self.usb:
            require(self.session.verified and self.eoir[857] and self.bus.acks,
                    'saisie USB incomplète')
            print('USB sous NT', self.session.done, 'commandes vérifiées via XHC1')
        elif extended:
            require(events['EL0 vérifié'] and events['invite visible'] and
                    events['invite visible'] == prompt_line(vm.mem_read(e.FB, FRAME_BYTES)),
                    'fin du diagnostic sans invite Windows vérifiée')
            print('Invite Windows PE visible après wpeinit, saisie non testée')
        print('GICv3, minuteur virtuel et mise à zéro d’une page par le noyau en émulation')


def watch_memory():
    # ru_maxrss est en octets sur Darwin, en Kio sur Linux.
    limit = 4 << (30 if sys.platform == 'darwin' else 20)
    while True:
        if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > limit:
            os.write(2, b'WinPE: limite de 4 Gio de RAM residente atteinte\n')
            os._exit(91)
        time.sleep(1)


def parse_options(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--phase1', action='store_true', help='vérifier le démarrage du primaire en phase 1')
    mode.add_argument('--drivers', action='store_true',
                      help='observer dix retours nuls du chargement des pilotes intégrés')
    mode.add_argument('--storage', action='store_true',
                      help='contrôler les retours des services de stockage du WIM')
    mode.add_argument('--user', dest='user_mode', action='store_true',
                      help='contrôler le stockage, les pilotes système et le premier SVC après smss.exe')
    mode.add_argument('--continue', dest='extended', action='store_true',
                      help='diagnostic prolongé, toute sortie sans preuve de console est un échec')
    mode.add_argument('--dual-entry', action='store_true',
                      help='deux moteurs, vérifier la première entrée secondaire de Windows PE')
    mode.add_argument('--usb-interactive', action='store_true',
                      help='choisir jusqu’à six commandes par USB sur le WIM original')
    mode.add_argument('--usb', action='store_true', help='clavier USB sur le WIM original')
    mode.add_argument('--keys', action='store_true',
                      help='tester ver via le clavier de console sur une copie du WIM')
    mode.add_argument('--interactive', action='store_true',
                      help='saisir jusqu’à seize lignes dans la console WinPE via stdin')
    parser.set_defaults(engines=1)
    engines = parser.add_mutually_exclusive_group()
    engines.add_argument('--octa', dest='engines', action='store_const', const=8,
                         help='maintenir huit moteurs pour phase1 ou drivers')
    engines.add_argument('--quad', dest='engines', action='store_const', const=4,
                         help='maintenir quatre moteurs pour phase1, drivers, continue ou USB')
    engines.add_argument('--dual', dest='engines', action='store_const', const=2,
                         help='maintenir deux moteurs pour phase1, drivers, continue ou USB')
    parser.add_argument('--all-cpus', action='store_true',
                        help='témoin avec les douze CPU déclarés et un seul moteur')
    parser.add_argument('media', type=Path)
    options, rest = parser.parse_known_args(argv)
    if options.dual_entry:
        if options.engines != 1:
            parser.error('--dual-entry sélectionne déjà deux moteurs')
        options.engines = 2
    elif options.engines == 8 and not (options.phase1 or options.drivers):
        parser.error('--octa exige --phase1 ou --drivers')
    elif options.engines > 1 and not (options.phase1 or options.drivers or options.extended or
                                      options.usb or options.usb_interactive):
        parser.error('--dual et --quad exigent --phase1, --drivers, --continue, --usb ou --usb-interactive')
    if options.engines > 1 and options.all_cpus:
        parser.error('choisir plusieurs moteurs ou le témoin à douze CPU déclarés')
    if options.usb_interactive:
        options.usb = True
    if options.usb:
        if options.all_cpus:
            parser.error('le profil USB ne prend pas en charge --all-cpus')
        options.extended = True
    if options.interactive:
        options.keys = True
    if options.keys:
        options.extended = True
    if options.all_cpus and (options.phase1 or options.drivers or options.storage or
                             options.user_mode or options.keys):
        parser.error('la vérification de phase 1 exige la MADT monocœur')
    return options, rest


def nt_seconds(options):
    if options.engines > 1 and not options.dual_entry:
        if options.engines == 8:
            return OCTA_DRIVERS_SECONDS if options.drivers else OCTA_PHASE1_SECONDS
        if options.drivers:
            return SMP_DRIVERS_SECONDS
        if options.extended:
            return QUAD_SECONDS if options.engines == 4 else 2400
        return 165
    if options.keys or options.usb:
        return KEYS_SECONDS
    if options.extended:
        return CONSOLE_SECONDS
    if options.user_mode:
        return 220
    if options.storage:
        return 160
    if options.drivers:
        return 130
    return 90 if options.phase1 or options.dual_entry else 45


def main():
    options, rest = parse_options(sys.argv[1:])
    sys.argv[1:] = rest
    Kernel.all_described = options.all_cpus
    if options.engines > 1 and (options.extended or options.drivers or options.engines == 8):
        signal.alarm(nt_seconds(options)+350)
    elif options.extended:
        signal.alarm(215 + nt_seconds(options))
    else:
        signal.alarm(475 if options.user_mode else 360)
    threading.Thread(target=watch_memory, daemon=True).start()
    folder = Path(tempfile.mkdtemp(dir='build', prefix='mu-winpe.'))
    with LabStop(folder/'STOP') as stop:
        print('Arrêt de cet essai par Ctrl+C ou création du fichier', stop.marker, flush=True)
        run_test(options, stop)
    signal.alarm(0)


def run_test(options, stop):
    loader = Kernel
    shared = None
    if options.usb:
        from winpe_usb import with_usb
        loader = with_usb(Kernel, options.usb_interactive)

    if options.engines > 1:
        from mu_layout import WINPE_USB
        from winpe_smp import Memory, with_secondary
        require(WINPE_USB == options.usb, 'profil SMP incompatible, vérifier OB_UC_WINPE_USB')
        loader = with_secondary(loader, Path(sys.argv[1]), options.engines)
        shared = Memory()

    class Monitored(loader):
        multicore = options.engines > 1 and not options.dual_entry

        def interrupted(self):
            return stop.requested

        def build(self):
            stop.vm = self.vm
            super().build()

    console = e.run(options.media, kernel=True, loader=Monitored, shared=shared, keys=options.keys,
                    interactive=options.interactive)
    if stop.requested:
        return
    seconds = nt_seconds(options)
    try:
        console.stage.initialize_nt(options.extended, phase1=options.phase1,
                                    drivers=options.drivers, storage=options.storage,
                                    user_mode=options.user_mode, keys=options.keys, seconds=seconds,
                                    terminal=Terminal() if options.interactive else None)
    finally:
        if options.extended:
            # Lire uniquement la surface vidéo émulée du profil de laboratoire.
            path = stop.marker.parent/'gop.bmp'
            save_frame(console.vm, path)
            print('Affichage de la VM', path, flush=True)
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print('Pic résident en Mio', peak >> (20 if sys.platform == 'darwin' else 10), flush=True)


if __name__ == '__main__':
    main()
