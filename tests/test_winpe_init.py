"""Initialisation NT en émulation, après ExitBootServices et l'entrée du noyau."""
import argparse
from collections import Counter
from dataclasses import replace
import os
from pathlib import Path
import re
import resource
import signal
import struct
import sys
import threading
import time

import test_mu_efi as e
from mu_boot import DISK, END, arm, require, uni
from mu_console import PC, PS
from mu_handoff import HOST
from mu_start import X0
from mu_volume import GIC42, checksum
from test_psci_timer import run_bounded

CPTR_EL3 = (3, 6, 1, 1, 2)
ELR_EL2 = (3, 4, 4, 0, 1)
FAR_EL2 = (3, 4, 6, 0, 0)
HPFAR_EL2 = (3, 4, 6, 0, 4)
DIST, REDIST, ITS = GIC42
ENTRY_RVA = 0xa5f7a0
BUGCHECK_RVA = 0x25d0f0
HALT_RVA = 0x452f20
BUGCHECK2_RVA = 0x25c400


def fault_ipa(esr, far, hpfar):
    # Translation fault d'étage 2, syndrome valide, hors parcours des tables EL1.
    require(esr >> 26 == 0x24 and esr & (1 << 24) and 4 <= esr & 63 <= 7
            and not esr & ((1 << 10) | (1 << 8) | (1 << 7)), 'faute MMIO inconnue')
    return ((hpfar >> 4 & 0xffffffffff) << 12) | (far & 4095)


def single_cpu(data):
    require(len(data) == 1064 and data[:4] == b'APIC' and sum(data) % 256 == 0, 'MADT')
    madt = bytearray(data)
    for i in range(12):
        start = 44+80*i
        require(madt[start:start+2] == bytes((11, 80)) and
                struct.unpack_from('<III', madt, start+4) == (i, i, 1), 'GICC inattendu')
        if i:
            madt[start+12] = 0
    return checksum(madt)


def service_name(vm, descriptor):
    # Premier argument du site PnpInitializeBootStartDriver de ce WIM.
    # Ne journaliser que le nom de service, jamais son chemin de registre.
    def read(address, length):
        data = bytearray()
        while length:
            if not 0xffff800000000000 <= address <= 0xffffffffffffffff:
                raise ValueError('adresse hors noyau')
            chunk = min(length, 4096-(address & 4095))
            ipa = e.kernel_ipa(vm, address)
            data.extend(vm.mem_read(e.physical(ipa), chunk))
            address += chunk
            length -= chunk
        return data

    try:
        size, capacity, address = struct.unpack('<HH4xQ', read(descriptor, 16))
        if not (0 < size <= min(capacity, 512)) or size % 2:
            return None
        name = read(address, size).decode('utf-16-le').rsplit('\\', 1)[-1]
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
    running = False
    all_described = False

    def configure_acpi(self, rsdp, expected):
        if self.all_described:
            return expected
        # Le banc NT n'exécute qu'un moteur. Maintenir les 12 emplacements
        # décrits par Mu, en déclarant indisponibles les 11 secondaires.
        vm = self.vm
        xsdt = e.pointer(vm, rsdp+24)
        size = int.from_bytes(vm.mem_read(xsdt+4, 4), 'little')
        require(36 <= size <= 65536 and (size-36) % 8 == 0, 'taille XSDT')
        addresses = [e.pointer(vm, xsdt+i) for i in range(36, size, 8)]
        targets = [a for a in addresses if vm.mem_read(a, 4) == b'APIC']
        require(len(targets) == 1, 'MADT absente ou répétée')
        data = expected[b'APIC']
        require(vm.mem_read(targets[0], len(data)) == data, 'MADT initiale')
        single = single_cpu(data)
        vm.mem_write(targets[0], single)
        print('MADT en RAM émulée, seul le CPU 0 est activé', flush=True)
        return {**expected, b'APIC': single}

    def build(self):
        require(os.environ.get('OB_UC_WINPE') == '1', 'moteur WinPE requis')
        super().build()
        vm = self.vm
        # Compléter la banque haute après le disque en RAM, sans alias bas.
        last = next(b for a, b, _ in vm.mem_regions() if a == DISK)
        require(e.BACKING >= END and last < END-0x10000000, 'chevauchement RAM')
        vm.mem_map(last+1, END-0x10000000-(last+1))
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

    def trace(self, vm, pc, size, user):
        if self.running and pc == HOST+self.eoi:
            self.eoir[vm.reg_read(X0) & 0xffffff] += 1
        if self.running and pc == HOST+0x784c:
            if vm.cpr_read(*e.timer.HCR) & 128:
                pmr = (vm.cpr_read(3, 4, 12, 11, 7) >> 24) & 255
                lrs = [vm.cpr_read(*e.timer.LR, i) for i in range(8)]
                require(any(v >> 62 == 1 and (v >> 48 & 255) < pmr for v in lrs),
                        'VI sans interruption éligible sous le PMR de Windows')
            return
        if self.running and pc == HOST+self.fiq:
            ctl = [vm.cpr_read(3, 3, 14, k, 1) for k in (2, 3)]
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
        self.mmio[ipa, bool(esr & 64), 1 << (esr >> 22 & 3)] += 1
        self.pending = (vm.cpr_read(*ELR_EL2), ipa)

    def returning(self, vm, pc, size, user):
        if self.pending is None:
            return
        origin, ipa = self.pending
        require(vm.reg_read(PS) & 31 == 9 and vm.cpr_read(*ELR_EL2) == origin+4,
                f'reprise MMIO incorrecte pour {ipa:#x}')
        self.pending = None
        self.resumed += 1

    def initialize_nt(self, extended=False, *, phase1=False, drivers=False, seconds=45):
        vm = self.vm
        base = vm.reg_read(PC)-ENTRY_RVA
        self.running = True
        # Une fenêtre distincte pour NT. Les échéances du chargeur ne doivent
        # pas épuiser le budget d'interruptions de l'horloge de Windows.
        e.timer.TICKS(vm._uch, seconds*256)
        hal = []
        clock = []
        pages = []
        exceptions = Counter()
        progress = []
        events = Counter()
        statuses = Counter()
        calls = {}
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
                if code == 0xa0 and cpu.reg_read(X0+1) == 0xbeef:
                    stop.append(f'PSCI {cpu.reg_read(X0+3):#x}, réponse {cpu.reg_read(X0+4):#x}')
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
            if not (extended or phase1 or drivers):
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

        def listen(addr, callback):
            signals.append(vm.hook_add(uni.UC_HOOK_CODE, callback, begin=addr, end=addr))

        listen(HOST+0x78a0, self.returning)
        listen(HOST+0x1d654, failed)
        listen(base+0x604800, vector)
        listen(base+0x47b9b0, enter)
        listen(base+0x4555c0, enter)
        listen(base+0x3ed568, zero)
        listen(base+0x201370, breakpoint)

        def milestone(cpu, pc, size, user):
            name = names[pc-base]
            if name in progress:
                return
            progress.append(name)
            print(name, flush=True)
            if phase1 and name == 'IoInitSystem':
                cpu.emu_stop()

        names = {0x647430: 'Phase1Initialization', 0xb0e888: 'KeStartAllProcessors',
                 0xaf2928: 'retour de KeStartAllProcessors', 0xb00a40: 'IoInitSystem',
                 0xb04620: 'IopInitializeBootDrivers', 0xb05f30: 'IopInitializeSystemDrivers',
                 0x9cf82c: 'retour de MiZeroPageCalibrate',
                 0x8ba790: 'NtCreateUserProcess', 0x604c00: 'KiUserExceptionHandler'}
        for offset in names:
            listen(base+offset, milestone)
        if extended or drivers:
            # L'horloge et les pilotes peuvent se répéter. Éviter les traces par appel.
            observation = {0x212ecc: 'CNTV_CVAL', 0x46f3d8: 'CNTV_CTL',
                           0x2124c0: 'HalpTimerClockInterrupt',
                           0xb029a8: 'IopInitializeBuiltinDriver', 0x7fdb70: 'IopLoadDriver'}

            def count(cpu, pc, size, user):
                events[observation[pc-base]] += 1
                if pc == base+0xb029a8 and cpu.reg_read(arm.UC_ARM64_REG_LR) == base+0xb0a260:
                    calls[cpu.reg_read(arm.UC_ARM64_REG_SP)] = service_name(cpu, cpu.reg_read(X0))

            def result(cpu, pc, size, user):
                name = returns[pc-base]
                status = cpu.reg_read(X0) & 0xffffffff
                statuses[name, status] += 1
                if name == 'pilote intégré':
                    service = calls.pop(cpu.reg_read(arm.UC_ARM64_REG_SP), None)
                    if status or events['IopInitializeBuiltinDriver'] <= 12:
                        print('Service', service or 'inconnu', hex(status), flush=True)
                if drivers and name == 'pilote intégré' and statuses[name, 0] == 10:
                    cpu.emu_stop()
                if name != 'pilote intégré':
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
            run_bounded(vm, vm.reg_read(PC), seconds)
        finally:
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
                  'syndromes EL1', {hex(k): n for k, n in exceptions.most_common(8)}, flush=True)
            for hook in signals:
                vm.hook_del(hook)
        require(not stop, str(stop))
        require(hal == [0], f'initialisation du distributeur incomplète {hal}')
        require(self.pending is None and self.resumed == sum(self.mmio.values()), 'MMIO sans reprise')
        for ipa, width in [(DIST+0xffe8, 4), (DIST+4, 4), (REDIST+8, 8), (ITS, 4)]:
            require(self.mmio[ipa, False, width], f'lecture GIC absente à {ipa:#x}')
        for i in range(8):
            require(self.mmio[ITS+0x100+8*i, False, 8], f'GITS_BASER{i} absent')
        require(any(v == 5 for p, v in self.timers) and self.eoir[18], 'PPI 18 non acquittée')
        require(clock and len(pages) >= 2, 'initialisation mémoire non observée')
        if phase1 or drivers:
            require(self.eoir[18] > 3, 'réarmement de CNTV interrompu')
            required = ['Phase1Initialization', 'KeStartAllProcessors',
                        'retour de KeStartAllProcessors', 'IoInitSystem']
            require([v for v in progress if v in required] == required, 'phase 1 incomplète')
            require(not (self.smc[0xc4000003] or self.smc[0x84000003]), 'CPU_ON en mode monocœur')
            print('Phase 1 sur le primaire, retour de KeStartAllProcessors sans CPU_ON, entrée dans IoInitSystem')
        if drivers:
            require('IopInitializeBootDrivers' in progress and statuses['pilote intégré', 0] == 10
                    and events['IopInitializeBuiltinDriver'] >= 10, 'retours pilotes absents')
            require(events['CNTV_CVAL'] > 3, 'réarmements CNTV manquants')
            print('Dix retours nuls de IopInitializeBuiltinDriver observés')
        require(not extended, 'fin du diagnostic sans invite Windows vérifiée')
        print('GICv3, minuteur virtuel et mise à zéro d’une page par le noyau en émulation')


def watch_memory():
    # ru_maxrss est en octets sur Darwin, en Kio sur Linux.
    limit = 4 << (30 if sys.platform == 'darwin' else 20)
    while True:
        if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > limit:
            os.write(2, b'WinPE: limite de 4 Gio de RAM residente atteinte\n')
            os._exit(91)
        time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--phase1', action='store_true', help='vérifier le démarrage du primaire en phase 1')
    mode.add_argument('--drivers', action='store_true',
                      help='observer dix retours nuls du chargement des pilotes intégrés')
    mode.add_argument('--continue', dest='extended', action='store_true',
                      help='diagnostic prolongé, toute sortie sans preuve de console est un échec')
    parser.add_argument('--all-cpus', action='store_true',
                        help='témoin avec les douze CPU déclarés et un seul moteur')
    parser.add_argument('media', type=Path)
    options, rest = parser.parse_known_args()
    if (options.phase1 or options.drivers) and options.all_cpus:
        parser.error('la vérification de phase 1 exige la MADT monocœur')
    sys.argv[1:] = rest
    Kernel.all_described = options.all_cpus
    signal.alarm(360)
    threading.Thread(target=watch_memory, daemon=True).start()
    console = e.run(options.media, kernel=True, loader=Kernel)
    seconds = 130 if options.extended or options.drivers else 90 if options.phase1 else 45
    console.stage.initialize_nt(options.extended, phase1=options.phase1,
                                drivers=options.drivers, seconds=seconds)
    signal.alarm(0)


if __name__ == '__main__':
    main()
