"""Amorçage PSCI des secondaires de Windows PE sur les grappes E et P du banc."""
import struct

import smp_recovery as recovery
import test_mu_psci as psci
import test_mu_secondary as smp
from test_mu_parallel import Core, Shared, hook
from test_psci_timer import GuestClock, ESR, SMC
from test_hv_timer import SYNC
from mu_boot import ADT, END, PCI, RAM, UART, arm, require, uni
from mu_console import PC, PS
from mu_handoff import ENTER, ERET, HOST
from mu_init import CORE_DATA
from mu_layout import WINPE, WINPE_USB
from mu_retry import VECTOR
from mu_stage2 import ADT_PAGE, BACKING, LOW, LOW_END, LOW_TAIL, PAGE
from mu_start import MPIDR, STARTED, X0
from mu_sync import IN_GUEST, u64

RETURN = HOST+0x78a0  # ERET après restauration des registres, image NT épinglée.


class Memory(Shared):
    """Les moteurs voient les mêmes pages hôte, tables et banques invitées."""
    extra_regions = (LOW_TAIL, BACKING, ADT_PAGE, UART, PCI, 0x300000000)

    def map(self, vm, address, length):
        if RAM <= address < END:
            require(address+length <= END, 'banque partagée hors RAM')
            self.extra_regions += (address,)
        super().map(vm, address, length)


def entry_address(ipa):
    require(not ipa & 3, 'entrée CPU_ON non alignée')
    if LOW <= ipa <= LOW_END-4:
        return BACKING+ipa-LOW
    if ADT <= ipa < ADT+PAGE:
        return ADT_PAGE+ipa-ADT
    require(RAM <= ipa <= END-4, 'entrée CPU_ON hors RAM')
    return ipa


class Secondary(Core):
    native_gic = True

    def start(self, client):
        vm = self.vm
        entry, context = client.request[2:]
        expected = bytes(client.vm.mem_read(entry_address(entry), 4))
        require(any(expected), 'entrée secondaire vide')
        vm.context_restore(self.accepted)
        vm.ctl_flush_tb()
        require(vm.cpr_read(*psci.TPIDR) == self.slot, 'mauvais CPU EL2')
        self.until(HOST+smp.INVOKE, entry)
        require(vm.reg_read(PS) & 31 == 5 and self.entries == [psci.ENTER_SECONDARY, ENTER, ERET],
                'ERET secondaire absent')
        require(vm.reg_read(X0) == context and
                all(vm.reg_read(X0+i) == 0 for i in range(1, 4)), 'contexte PSCI non transmis')
        require(vm.mem_read(entry_address(entry), 4) == expected, 'code secondaire incohérent')
        require(recovery.gate(vm, self.slot) == 11 and
                vm.mem_read(STARTED+self.slot, 1) == b'\1' and
                vm.mem_read(CORE_DATA+32*self.cpu, 4) == bytes(4) and
                u64(vm, IN_GUEST) == (self.mask | 1 | (1 << self.slot)),
                'secondaire non publié dans m1n1')
        print(f'CPU {self.cpu}, admission PSCI, ERET et contexte PSCI vérifiés', flush=True)
        seen = []

        def observe(cpu, pc, size, data):
            require(cpu.reg_read(PS) & 31 == 5 and size == 4, 'sortie du secondaire hors EL1h')
            entry_address(pc)
            seen.append(pc)

        marker = vm.hook_add(uni.UC_HOOK_CODE, observe)
        try:
            vm.ctl_flush_tb()
            vm.emu_start(entry, 0, count=8)
        finally:
            vm.hook_del(marker)
        require(len(seen) == 8 and seen[0] == entry and len(set(seen)) > 1 and
                vm.reg_read(PS) & 31 == 5 and vm.reg_read(PC) != entry, f'CPU {self.cpu} sans progression')
        print(f'CPU {self.cpu}, premières instructions du point d’entrée invité exécutées', flush=True)


def with_secondary(base, ref, count=2):
    require(count in (2, 4, 8), 'nombre de CPU inattendu')
    if WINPE_USB:
        from dataclasses import replace
        profile_usb = replace(base.profile, manifest='audit/t6040-winpe-pair.sha256',
                              begin=0x8fca0, end=0x95208)

    class Group(base):
        if WINPE_USB:
            profile = profile_usb
        engines = count
        request = None
        returned = False

        def signal(self, vm, pc, size, data):
            require(self.running and self.request and len(self.phases) < 3, 'signal SMP inattendu')
            phase, packet = recovery.signal(vm, self.core.slot, None)
            require(phase == (4, 6, 8)[len(self.phases)], 'ordre MMU, init, entrée')
            self.phases.append(phase)
            if phase == 4:
                self.core.mask = u64(vm, IN_GUEST)
                require(not self.core.mask & ~self.online, 'masque initial incohérent')
            else:
                self.core.receive(phase, packet)
            print(f'CPU {self.core.cpu}, phase SMP acquittée', phase, flush=True)

        def trace(self, vm, pc, size, user):
            if self.running and pc == HOST+SYNC and vm.cpr_read(*ESR) == SMC:
                args = struct.unpack('<4Q', vm.mem_read(vm.reg_read(X0), 32))
                if args[0] == psci.ON64:
                    require(self is self.stage and not self.request, 'appelant CPU_ON inattendu')
                    target = args[1] & ~(1 << 31)
                    matches = [c for i, c in self.cores.items() if self.affinities[i] == target]
                    require(len(matches) == 1, 'cible CPU_ON inattendue')
                    self.core = matches[0]
                    require(not self.online & (1 << self.core.slot), 'CPU_ON répété')
                    self.phases = []
                    self.returned = False
                    entry_address(args[2])
                    self.request = args
                    self.resume = vm.cpr_read(3, 4, 4, 0, 1)+4
                    self.mode = vm.cpr_read(3, 4, 4, 0, 0) & 31  # SPSR_EL2
                    require(self.mode in (4, 5), 'CPU_ON hors EL1')
                    print('Appelant PSCI', 'EL1t' if self.mode == 4 else 'EL1h', flush=True)
                    print('CPU_ON demandé pour le CPU', self.core.cpu, flush=True)
            super().trace(vm, pc, size, user)

        def returning(self, vm, pc, size, user):
            super().returning(vm, pc, size, user)
            if self.request and not self.returned:
                status = vm.reg_read(X0)
                require(not status and self.phases == [4, 6, 8],
                        f'CPU_ON refusé {status:#x}, phases {self.phases}')
                require(vm.cpr_read(3, 4, 4, 0, 1) == self.resume, 'reprise SMC inattendue')
                require(vm.cpr_read(3, 4, 4, 0, 0) & 31 == self.mode, 'pile de retour modifiée')
                self.returned = True
                vm.emu_stop()

        def prepare_secondary(self):
            require(WINPE and isinstance(self.vm.shared_ram, Memory), 'moteur WinPE partagé requis')
            require(self.usb == WINPE_USB, 'sélectionner les sites SMP du bon profil USB')
            vm = self.vm
            self.stage = self  # Interface de Core.setup_cpu, commune avec le banc Mu.
            self.clock = GuestClock(vm)
            self.gxf = smp.gxf_entry(ref, self.text)
            self.cores = {}
            self.online = 1
            self.links = {0: self}
            for index in range(1, self.engines):
                core = self.cores[index] = Secondary()
                core.setup_cpu(index, self, None)
                second = core.vm
                second.cpr_write(3, 4, 12, 0, 0, VECTOR)
                second.cpr_write(3, 4, 0, 0, 5, (1 << 31) | self.affinities[index])
                second.cpr_write(3, 6, 1, 1, 2, vm.cpr_read(3, 6, 1, 1, 2))
                second.reg_write(arm.UC_ARM64_REG_CPACR_EL1, 3 << 20)
                # Signaler la disponibilité de la boîte uniquement après création du moteur.
                box = MPIDR+64*core.slot
                require(not u64(vm, box+8) and not u64(vm, box+16), 'boîte initiale occupée')
                second.mem_write(box+8, struct.pack('<Q', 1))
                require(u64(vm, box+8) == 1, 'boîte non partagée')
            hook(vm, self.signal, HOST+recovery.SIGNAL)
            vm.ctl_flush_tb()

        def initialize_nt(self, *args, **kwargs):
            self.prepare_secondary()
            super().initialize_nt(*args, **kwargs)
            if not self.multicore:
                self.finish_secondary()

        def execute_nt(self, base, seconds, probes, finished):
            if not self.multicore:
                return super().execute_nt(base, seconds, probes, finished)
            import time
            from winpe_pair import run_group
            deadline = time.monotonic()+seconds
            super().execute_nt(base, min(seconds, 100), probes, finished)
            if finished():
                return
            self.finish_secondary()
            run_group(self, base, deadline, probes, finished)

        def finish_secondary(self):
            vm = self.vm
            require(self.returned and vm.reg_read(PC) == RETURN, 'CPU_ON non observé')
            require(recovery.gate(vm, self.core.slot) == 9, 'admission prématurée')
            self.core.start(self)
            # Une FIQ peut être servie entre ERET et le premier bloc en EL1.
            # Arrêter sur le PC de reprise, sans supposer un nombre fixe de pas.
            reached = []

            def resume(cpu, pc, size, data):
                reached.append((pc, cpu.reg_read(PS) & 31, cpu.reg_read(X0)))
                cpu.emu_stop()

            marker = vm.hook_add(uni.UC_HOOK_CODE, resume, begin=self.resume, end=self.resume)
            try:
                vm.ctl_flush_tb()
                vm.emu_start(RETURN, 0, count=200000)
            finally:
                vm.hook_del(marker)
            require(len(reached) == 1 and reached[0][0] == self.resume and
                    vm.reg_read(PC) == self.resume, f'adresse de reprise incorrecte, passages {len(reached)}')
            require(reached[0][1] == self.mode, f'mode de reprise {reached[0][1]} au lieu de {self.mode}')
            require(reached[0][2] == 0, 'retour de CPU_ON non nul en EL1')
            self.online |= 1 << self.core.slot
            self.request = None
            print('CPU 0 de retour en EL1, CPU_ON réussi', flush=True)

    return Group
