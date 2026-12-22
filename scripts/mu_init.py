"""Initialisation de l’hyperviseur compilé avant le lancement assisté de Mu."""
import struct

from mu_boot import BASE, arm, require, uni
from mu_console import PC, PS
from mu_handoff import HOST, call, main
from mu_stage2 import INIT
from mu_start import QUEUES, TICK, VGIC, X0, Start
from mu_sync import u64

HV_INIT, ROUTES, WRITE_HCR, INVALIDATE = 0x18068, 0x2b984, 0x18168, 0x182ec
PCIE, USB, SMP, WFE, WDT, INPUT, PSCI = 0x53e34, 0x5c690, 0x58e74, 0x598b0, 0x3cf64, 0x2c3bc, 0x3d95c
STUBS = (PCIE, USB, SMP, WFE, WDT, INPUT, PSCI)
VBAR, HACR_READ, HACR_WRITE = 0x181a0, 0x181a8, 0x181b8
OPCODES = {WRITE_HCR: 0xd51c1108, VBAR: 0xd51dc008, HACR_READ: 0xd53c11e8,
           HACR_WRITE: 0xd51c11e8, INVALIDATE: 0xd50c839f}
CNTHCTL = (3, 4, 14, 1, 0)
# MRS X0, ID_AA64MMFR0_EL1 dans PrePi et ID_AA64PFR0_EL1 dans DXE.
ID_READS = {BASE+0x12284: (0xd5380700, 7), 0x9fd8eeeac: (0xd5380400, 4)}
ORDER = (HV_INIT, PCIE, USB, SMP, WFE, WDT, INIT, ROUTES, INPUT, WRITE_HCR,
         VBAR, HACR_READ, HACR_WRITE, PSCI, VGIC, QUEUES, INVALIDATE)


class Init(Start):
    trace_prefix = 'init.'
    translation_ready = True
    guest_hcr = 0x300800c2039  # TEA (bit 37) ignoré par le modèle du banc

    def initialize(self):
        self.prepare_platform()
        self.setup_hv()

    def platform(self, vm, pc, size, data):
        require(vm.reg_read(PS) & 31 == 9, 'hv_init hors EL2h')
        off = pc-HOST
        self.visits.append(off)
        if off in STUBS:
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
        hooks = [vm.hook_add(uni.UC_HOOK_CODE, self.platform, begin=HOST+off, end=HOST+off)
                 for off in ORDER]
        try:
            require(call(vm, HV_INIT, limit=2000000) == 1, 'hv_init refusé')
        finally:
            for hook in hooks:
                vm.hook_del(hook)
        require(tuple(self.visits) == ORDER, 'ordre de hv_init')
        self.interval = u64(vm, TICK)

    def setup_hv(self):
        vm = self.vm
        self.check_registers(True)
        require(self.hacr == 1 << 56, 'HACR de hv_init')
        hz = vm.cpr_read(3, 3, 14, 0, 0)
        require(0 < self.interval == hz//5000 and
                struct.unpack('<5Q', vm.mem_read(TICK, 40)) ==
                (self.interval, self.interval, 0, 0, hz//100), 'minuteurs de hv_init')
        require(vm.cpr_read(*CNTHCTL) == 0xc00, 'CNTHCTL_EL2')

    def enable(self):
        super().enable()
        # Hors VHE, le modèle utilise les bits 0 et 1 pour le compteur et le minuteur.
        self.vm.cpr_write(*CNTHCTL, 0xc03)
        self.id_reads = set()
        for pc, info in ID_READS.items():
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
        require(self.id_reads == set(ID_READS), 'lectures ID manquantes')
        print('hv_init → stage 2, vGIC, minuteur → hv_start (plateforme simulée)')


if __name__ == '__main__':
    main(stage2=Init)
