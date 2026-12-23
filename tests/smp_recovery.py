"""Signaux SMP synthétiques de l'image t6040-smp. Les délais restent dans m1n1."""
from dataclasses import replace
import struct

import test_mu_psci as p
from mu_layout import init_callback, site, sites
from mu_boot import require
from mu_console import PC
from mu_handoff import HOST
from mu_init import Init, CORE_DATA
from mu_start import MPIDR, SECONDARY, STARTED, X0
from mu_sync import u64

PROFILE = replace(Init.profile, manifest='audit/t6040-smp.sha256', begin=0x8bac8, end=0x91018)
SIGNAL, SEV, MMU = sites(0x77e60, 0x77ea4, 0x4ff98)
GATES = HOST+site(0xbb9160)
LAUNCH = HOST+site(0x109548)
FAULTS = (4, 5, 6, 7, 8)  # réception MMU, fin MMU, réception init, fin init, réception entrée


def gate(vm, slot):
    return int.from_bytes(vm.mem_read(GATES+4*slot, 4), 'little')


def signal(vm, slot, fault):
    """Simuler les réponses jusqu'à la panne. Ne jamais fabriquer le retour PSCI."""
    require(vm.reg_read(X0) == slot and vm.reg_read(PC) == HOST+SIGNAL, 'signal SMP inattendu')
    box = MPIDR+64*slot
    packet = struct.unpack('<5Q', vm.mem_read(box+16, 40))
    phase, arg = {HOST+MMU: (4, 0), HOST+init_callback(p.INIT_SECONDARY): (6, SECONDARY),
                  HOST+p.ENTER_SECONDARY: (8, LAUNCH+40*slot)}[packet[0]]
    require(packet[1:] == (arg, 0, 0, 0), 'arguments de la commande SMP')
    require(vm.reg_read(X0+19) == phase and gate(vm, slot) == (2 if phase == 8 else 1),
            'phase de démarrage')
    vm.reg_write(PC, HOST+SEV)
    if phase == 4 or fault is not None:
        # MMU hôte simulée. Pour une panne, seul le transport est nécessaire.
        if fault != phase:
            vm.mem_write(box+8, struct.pack('<Q', u64(vm, box+8)+1))
            if phase != 8 and fault != phase+1:
                vm.mem_write(box+16, bytes(8))
    return phase, packet


class Failures:
    def __init__(self, vm, affinities):
        self.targets = dict(zip(affinities[1:6], FAULTS))
        self.pages = {}
        self.phases = {}
        for slot in range(1, 6):
            vm.mem_write(MPIDR+64*slot+8, struct.pack('<Q', 1))

    def publish(self, vm, request):
        _, target, page, arg = request
        slot = p.SLOTS[self.targets[target]-3]
        require(page == arg and page > 0xffffffff and page % 4096 == 0, 'page de panne')
        if target not in self.pages:
            require(page not in self.pages.values(), 'page réutilisée')
            self.pages[target] = page
            self.phases[target] = []
        phase, _ = signal(vm, slot, self.targets[target])
        self.phases[target].append(phase)

    def verify(self, vm, healthy):
        expected = []
        require(healthy not in self.pages.values(), 'page du CPU sain réutilisée')
        for target, fault in self.targets.items():
            cpu = fault-3
            slot = p.SLOTS[cpu]
            page = self.pages[target]
            require(self.phases[target] == list(range(4, fault+1, 2)), 'commande répétée ou absente')
            require(gate(vm, slot) == fault and vm.mem_read(STARTED+slot, 1) == bytes(1),
                    'emplacement non isolé')
            require(vm.mem_read(CORE_DATA+32*cpu, 4) == struct.pack('<I', 1), 'domaine non OFF')
            require(u64(vm, page+16) == 0 and u64(vm, LAUNCH+40*slot+8) == page,
                    'contexte tardif réutilisé')
            expected.extend([(p.ON64, target, page, page, -6), (p.INFO64, target, 0, 0, 1),
                             (p.ON64, target, page, page+16, -3)])
        return expected
