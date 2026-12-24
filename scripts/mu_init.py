"""Initialisation de l’hyperviseur compilé avant le lancement assisté de Mu."""
import struct

from mu_layout import site, sites
from mu_boot import BASE, arm, require, uni
from mu_console import PC, PS
from mu_handoff import HOST, call, main
from mu_stage2 import INIT
from mu_start import QUEUES, TICK, VGIC, X0, Start
from mu_sync import u64

HV_INIT, ROUTES, WRITE_HCR, INVALIDATE = 0x18068, site(0x2b984), 0x18168, 0x182ec
PCIE, USB, SMP, WFE, WDT, INPUT, PSCI = sites(0x54808, 0x5d064, 0x59848, 0x5a284, 0x3cf64, 0x2c3bc, 0x3db28)
MALLOC, DOMAINS, LIMITS = sites(0x690fc, 0x3e540, 0x3e700)
LOCKS = HOST+0xc70000
CORE_DATA, CLUSTERS, CORE_COUNT = HOST+site(0xba9450), HOST+site(0xba9750), HOST+site(0xba9760)
CPU_NODES, PARENTS = HOST+site(0xba9800), HOST+site(0xbaa434)
STUBS = (PCIE, USB, SMP, WFE, WDT, INPUT)
VBAR, HACR_READ, HACR_WRITE = 0x181a0, 0x181a8, 0x181b8
OPCODES = {WRITE_HCR: 0xd51c1108, VBAR: 0xd51dc008, HACR_READ: 0xd53c11e8,
           HACR_WRITE: 0xd51c11e8, INVALIDATE: 0xd50c839f}
CNTHCTL = (3, 4, 14, 1, 0)
# MRS X0, ID_AA64MMFR0_EL1 dans PrePi et ID_AA64PFR0_EL1 dans DXE.
ID_READS = {BASE+0x12284: (0xd5380700, 7), 0x9fd8eeeac: (0xd5380400, 4)}
ORDER = (HV_INIT, PCIE, USB, SMP, WFE, WDT, INIT, ROUTES, INPUT, WRITE_HCR,
         VBAR, HACR_READ, HACR_WRITE, PSCI, MALLOC, DOMAINS, LIMITS, VGIC, QUEUES, INVALIDATE)


class Init(Start):
    trace_prefix = 'init.'
    translation_ready = True
    initial_cnthctl = 0xc00
    id_sites = ID_READS
    init_sites = ORDER
    guest_hcr = 0x300800c2039  # TEA (bit 37) ignoré par le modèle du banc

    def initialize(self):
        self.prepare_platform()
        self.setup_hv()

    def platform(self, vm, pc, size, data):
        require(vm.reg_read(PS) & 31 == 9, 'hv_init hors EL2h')
        # Les points d’arrêt peuvent être déplacés dans une autre édition de liens.
        off = data if data is not None else pc-HOST
        self.visits.append(off)
        if off == MALLOC:
            require(vm.reg_read(X0) == 64, 'taille des verrous PSCI')
            vm.reg_write(X0, LOCKS)
            vm.reg_write(PC, vm.reg_read(arm.UC_ARM64_REG_LR))
        elif off in STUBS:
            if off == INPUT:
                # Échec de la prévalidation SPI.
                vm.mem_write(vm.reg_read(X0), struct.pack('<3I', 0, 2, 2))
            # Aucun cœur lancé, seul le résultat de smp_start_secondaries est fourni.
            vm.reg_write(X0, int(off == SMP))
            vm.reg_write(PC, vm.reg_read(arm.UC_ARM64_REG_LR))
        elif off == WRITE_HCR:
            require(vm.reg_read(X0+8) == 0x320800c2039, 'politique HCR de hv_init')
        elif off in (VBAR, HACR_READ, HACR_WRITE):
            if off == VBAR:
                vm.cpr_write(3, 0, 12, 0, 0, vm.reg_read(X0+8))
            elif off == HACR_READ:
                vm.reg_write(X0+8, self.hacr)
            else:
                self.hacr = vm.reg_read(X0+8)
            vm.reg_write(PC, pc+4)

    def run_platform(self):
        vm = self.vm
        self.visits = []
        for off, op in OPCODES.items():
            require(vm.mem_read(HOST+off, 4) == struct.pack('<I', op), 'opcode de hv_init')
        hooks = [vm.hook_add(uni.UC_HOOK_CODE, self.platform, event, begin=HOST+off, end=HOST+off)
                 for off, event in zip(self.init_sites, ORDER, strict=True)]
        try:
            require(call(vm, HV_INIT, limit=2000000) == 1, 'hv_init refusé')
        finally:
            for hook in hooks:
                vm.hook_del(hook)
        require(tuple(self.visits) == ORDER, 'ordre de hv_init')
        self.interval = u64(vm, TICK)

    def check_psci(self, *, all_on=False, retired=()):
        vm = self.vm
        for ptr, expected in ((CLUSTERS, 3), (CORE_COUNT, 12)):
            require(vm.mem_read(ptr, 4) == struct.pack('<I', expected), 'taille topologie PSCI')
        for i in range(4):
            require(struct.unpack('<qi', vm.mem_read(LOCKS+16*i, 12)) == (-1, 0), 'verrou PSCI')
            domain = struct.unpack('<IIIBBH', vm.mem_read(PARENTS+16*i, 16))
            expected = (0, 12, 0xffffffff, 0, 2, 0) if not i else (
                (i-1)*4, 4, 0, 0 if all_on or i == 1 else 2, 1, i)
            require(domain == expected, 'domaine PSCI')
        for i, affinity in enumerate(self.affinities):
            node = struct.unpack('<QI', vm.mem_read(CPU_NODES+128*i, 12))
            require(node == (affinity | 1 << 31, 1+i//4), 'MPIDR ou parent PSCI')
            data = struct.unpack('<8I', vm.mem_read(CORE_DATA+32*i, 32))
            # ob_psci_offline retire l'affinité. Le CPU reste alimenté en WFE à EL2.
            powered_off = i != 0 and not all_on
            offline = powered_off or i in retired
            require(data == (int(offline), 3, 2 if powered_off else 0, i, i//4, 0, affinity & 0xffff, i%4),
                    f'état du CPU PSCI {i} {data[:3]}')

    def setup_hv(self):
        vm = self.vm
        self.check_registers(True)
        self.check_psci()
        require(self.hacr == 1 << 56, 'HACR de hv_init')
        hz = vm.cpr_read(3, 3, 14, 0, 0)
        require(0 < self.interval == hz//5000 and
                struct.unpack('<5Q', vm.mem_read(TICK, 40)) ==
                (self.interval, self.interval, 0, 0, hz//100), 'minuteurs de hv_init')
        require(vm.cpr_read(*CNTHCTL) == self.initial_cnthctl, 'CNTHCTL_EL2')

    def enable(self):
        super().enable()
        # Hors VHE, le modèle utilise les bits 0 et 1 pour le compteur et le minuteur.
        self.vm.cpr_write(*CNTHCTL, 0xc03)
        self.watch_ids()

    def watch_ids(self):
        self.id_reads = set()
        for pc, info in self.id_sites.items():
            self.init_hooks.append(self.vm.hook_add(uni.UC_HOOK_CODE, self.read_id, info,
                                                    begin=pc, end=pc))
        self.vm.ctl_flush_tb()

    def read_id(self, vm, pc, size, info):
        # TID3 reste actif. Le banc ne distribue pas les exceptions MRS à m1n1.
        op, crm = info
        require(vm.reg_read(PS) & 31 == 5 and vm.mem_read(pc, 4) == struct.pack('<I', op),
                'lecture ID hors profil')
        self.id_reads.add(pc)
        vm.reg_write(X0, vm.cpr_read(3, 0, 0, crm, 0))
        vm.reg_write(PC, pc+4)

    def verify_guest(self):
        super().verify_guest()
        require(self.id_reads == set(self.id_sites), 'lectures ID manquantes')
        print('hv_init → stage 2, PSCI, vGIC, minuteur → hv_start (plateforme simulée)')


if __name__ == '__main__':
    main(stage2=Init)
