"""Entrée de hv_start avec le firmware Mu et les deux ADT synthétiques."""
import json
import struct

from mu_layout import site
from mu_volume import GIC42
from mu_boot import ADT, BASE, adt, arm, require, uni
from mu_console import PC, PS
from mu_handoff import CALL, ENTER, HOST, REGS, STACK, STOP, call, main
from mu_recover import Recover
from mu_retry import VECTOR
from mu_stage2 import ADT_PAGE, MAP, PAGE, POOL, Stage2
from mu_sync import IN_GUEST, TIMER, check_lock, u64
from topology import FIXTURE, validate

# Offsets dans le profil t6040-stop contrôlé par empreinte.
START, BOOT_CPU, CHIP = 0x18518, HOST+site(0xf8f40), HOST+site(0xf8b74)
TICK, SHOULD_EXIT, STARTED = HOST+site(0x109460), HOST+site(0x109488), HOST+site(0x1094a0)
SECONDARY, PINNED, LR_COUNT = HOST+site(0x1094b8), HOST+site(0x109538), HOST+site(0xbaa4ea)
TREE_PTR, TREE_SIZE = HOST+site(0xbb0d20), HOST+site(0xbb0d40)+0x68
HOST_TREE, ALIAS = 0x844000000, 0x5300000000
VGIC, QUEUES, HEAP = site(0x41970), site(0x1ebf8), HOST+0x17e6c
VBASE, NCPU, MPIDR = HOST+site(0xbaa510), HOST+site(0xbaa4e8), HOST+site(0xbaf678)
SIZES = (0x57a0, 12*0x41d8, 0x1fff0)
BLOCKS = (HOST+0xc00000, HOST+0xc10000, HOST+0xc50000)
X0, X1, X2 = arm.UC_ARM64_REG_X0, arm.UC_ARM64_REG_X1, arm.UC_ARM64_REG_X2
# Registres Apple, GIC virtuel et minuteur de démarrage du CPU 0.
READS = {0x18624: 0xd53c11e9, 0x18668: 0xd53cf4e8, 0x18670: 0xd53efe88,
         0x18678: 0xd53efea8, 0x18684: 0xd53efee8, 0x186ac: 0xd53efec8,
         0x186d0: 0xd53ef108, 0x186d8: 0xd53ef148, site(0x40acc): 0xd53ccb28}
ELRSR = site(0x40d20)  # ICH_ELRSR_EL2 lu au retour de l’exception de PrePi
WRITES = {0x186e0: 0xd51df16a, site(0x40b50): 0xd51ccbe8, site(0x40b54): 0xd51ccbe9,
          site(0x40b58): 0xd51ccb0a, 0x18744: 0xd51be208, 0x18748: 0xd51be229,
          **{site(0x40b1c)+4*i: 0xd51ccc0a+32*i for i in range(8)}}


class Start(Recover):
    trace_prefix = 'start.'
    vbase = VBASE
    adt_count = HOST+site(0x11d840)
    start, frame = START, 0x50
    seed_guest = False
    guest_hcr = Stage2.guest_hcr | (1 << 13)  # hv_wfx_policy, WFI

    hacr = 0

    def run_platform(self):
        call(self.vm, VGIC, limit=1000000)
        call(self.vm, QUEUES)

    def init_vgic(self):
        vm = self.vm
        # Le tableau hôte comporte deux emplacements inutilisés, 8 et 9.
        rows = json.loads(FIXTURE.read_text())
        validate(rows)
        self.affinities = [row['reg'] | (int(row['kind'] == 'P') << 16) for row in rows]
        for row, affinity in zip(rows, self.affinities):
            vm.mem_write(MPIDR+64*row['cpu_id'], struct.pack('<Q', affinity))
        require(vm.mem_read(NCPU, 2) == bytes(2) and vm.mem_read(self.vbase, 24) == bytes(24),
                'configuration vGIC préremplie')
        allocations = []

        def alloc(cpu, pc, size, data):
            i = len(allocations)
            require(i < len(SIZES) and cpu.reg_read(X0) == SIZES[i], 'allocation vGIC')
            allocations.append(BLOCKS[i])
            cpu.reg_write(X0, BLOCKS[i])
            cpu.reg_write(PC, cpu.reg_read(arm.UC_ARM64_REG_LR))

        hook = vm.hook_add(uni.UC_HOOK_CODE, alloc, begin=HEAP, end=HEAP)
        try:
            self.run_platform()
        finally:
            vm.hook_del(hook)
        require(tuple(allocations) == BLOCKS, 'allocations vGIC incomplètes')
        self.maps.extend((ipa, 0, length, 0, 3) for ipa, length in
                         zip(GIC42, (0x10000, 0x180000, 0x10000)))
        require(self.snapshot() == self.maps, 'journal vGIC')
        self.check_vgic()

    def check_vgic(self):
        vm = self.vm
        require(vm.mem_read(NCPU, 2) == struct.pack('<H', 12), 'nombre de CPU du vGIC')
        require(struct.unpack('<3Q', vm.mem_read(self.vbase, 24)) == GIC42, 'bases du vGIC')
        require(vm.mem_read(self.adt_count, 4) == struct.pack('<I', 12), 'nombre de CPU de l’ADT')
        require(u64(vm, HOST+site(0xbaa4e0)) == BLOCKS[1], 'base des redistributeurs')
        for i, affinity in enumerate(self.affinities):
            expected = (affinity << 32) | (i << 8) | (0x39 if i == 11 else 0x29)
            require(u64(vm, BLOCKS[1]+0x41d8*i+8) == expected, 'affinité GICR_TYPER')

    def prepare_platform(self):
        vm = self.vm
        # Préconditions normalement fournies par le démarrage de m1n1 et hv_init.
        tree = adt(True, chosen=[('host-padding', bytes([0x5a])*PAGE)])
        require(PAGE < len(tree) < 2*PAGE, 'taille ADT hôte')
        self.tree = tree.ljust(2*PAGE, b'\0')
        vm.mem_map(HOST_TREE, len(self.tree))
        vm.mem_write(HOST_TREE, self.tree)
        vm.mem_write(TREE_PTR, struct.pack('<Q', HOST_TREE))
        vm.mem_write(TREE_SIZE, struct.pack('<I', len(tree)))
        vm.mem_write(CHIP, struct.pack('<I', 0x6040))
        vm.mem_write(BOOT_CPU, bytes(4))
        vm.mem_write(SHOULD_EXIT, bytes([1])*24)
        vm.mem_write(STARTED, bytes([1])*24)
        self.init_vgic()

    def setup_hv(self):
        self.prepare_platform()
        vm = self.vm
        hz = vm.cpr_read(3, 3, 14, 0, 0)
        self.interval = call(vm, site(0x43ccc), hz, call(vm, site(0x43ca4)))
        require(0 < self.interval == hz//5000, 'intervalle de démarrage')
        vm.mem_write(TICK, struct.pack('<Q', self.interval))

    def enable(self):
        vm = self.vm
        self.setup_hv()
        super().enable()
        self.writes = []
        self.init_reads = []
        self.events = []
        self.init_hooks = []
        for off, op in {**READS, **WRITES, ELRSR: 0xd53ccba8}.items():
            require(vm.mem_read(HOST+off, 4) == struct.pack('<I', op), 'opcode de hv_start')
            self.listen(off, self.system, op)
        for off in (START, MAP, CALL, ENTER):
            self.listen(off, self.observe_start)
        self.listen(self.profile.alloc, self.service)
        vm.reg_write(X0, BASE)
        vm.reg_write(X1, REGS)
        vm.reg_write(arm.UC_ARM64_REG_LR, STOP)
        vm.ctl_flush_tb()

    def listen(self, offset, fn, data=None):
        pc = HOST+offset
        self.init_hooks.append(self.vm.hook_add(uni.UC_HOOK_CODE, fn, data, begin=pc, end=pc))

    def system(self, vm, pc, size, op):
        require(vm.reg_read(PS) & 31 == 9, 'accès système hors EL2h')
        off = pc-HOST
        reg = X0+(op & 31)
        if off in READS or off == ELRSR:
            self.init_reads.append(off)
            vm.reg_write(reg, {0x18624: self.hacr, site(0x40acc): 7, ELRSR: 0xff}.get(off, 0))
        else:
            value = vm.reg_read(reg)
            self.writes.append((off, value))
            if off == 0x186e0:
                self.host.shadow[TIMER] = value
        vm.reg_write(PC, pc+4)

    def descriptor(self, ipa):
        table = POOL
        for shift in (36, 25):
            desc = u64(self.vm, table+8*((ipa >> shift) & 0x7ff))
            if not desc:
                return 0
            table = desc & -PAGE
            require(POOL <= table < self.cursor and desc == table | 3, 'table ADT hors réserve')
        return u64(self.vm, table+8*((ipa >> 14) & 0x7ff))

    def check_alias(self, restored):
        for delta in (-PAGE, 0, PAGE, 2*PAGE):
            expected = (HOST_TREE+delta) | 0x7ff if 0 <= delta < len(self.tree) else 0
            require(self.descriptor(ALIAS+delta) == expected, 'étendue de la fenêtre ADT')
        require(self.descriptor(HOST_TREE) == self.descriptor(HOST_TREE+PAGE) == 0,
                'accès direct à la mémoire de l’ADT hôte')
        require(self.descriptor(ADT) == (ADT_PAGE | 0x7ff if restored else 0), 'ADT de Mu')
        require(self.vm.mem_read(HOST_TREE, len(self.tree)) == self.tree, 'ADT hôte modifié')

    def observe_start(self, vm, pc, size, data):
        off = pc-HOST
        self.events.append(off)
        if off == START:
            require((vm.reg_read(X0), vm.reg_read(X1)) == (BASE, REGS), 'arguments hv_start')
            require(u64(vm, IN_GUEST) == 0, 'masque invité prérempli')
        elif off == MAP:
            check_lock(vm, False)
            require((vm.reg_read(X0), vm.reg_read(X1), vm.reg_read(X2)) ==
                    (ALIAS, HOST_TREE, len(self.tree)), 'paramètres de la fenêtre ADT')
        elif off == CALL:
            self.check_alias(False)
            self.maps.append((ALIAS, HOST_TREE | 0x7fc, len(self.tree), 1, 1))
        elif off == ENTER:
            require(self.events == [START, MAP, CALL, ENTER], 'ordre hv_start')
            require(vm.reg_read(arm.UC_ARM64_REG_SP) == HOST+STACK-self.frame, 'pile hv_start')
            require(vm.mem_read(SHOULD_EXIT, 24) == bytes(24), 'demande de sortie résiduelle')
            require(vm.mem_read(STARTED, 24) == bytes([1])+bytes(23), 'CPU de démarrage')
            require(vm.mem_read(PINNED, 8) == bytes([255])*8, 'sélection du CPU')
            require(vm.cpr_read(3, 0, 12, 0, 0) == VECTOR, 'VBAR_EL1')
            require(vm.mem_read(LR_COUNT, 1) == bytes([8]), 'nombre de registres de liste')
            require(struct.unpack('<5Q', vm.mem_read(SECONDARY, 40)) ==
                    (self.guest_hcr, self.hacr, 0x4b594, POOL, 0), 'état EL2 sauvegardé')
            require(self.init_reads == list(READS), 'lectures système hv_start')
            expected = [(0x186e0, 3), (site(0x40b50), 0), (site(0x40b54), 0xff000000), (site(0x40b58), 0x1405)]
            expected.extend((site(0x40b1c)+4*i, 0) for i in range(8))
            expected.extend([(0x18744, self.interval), (0x18748, 1)])
            require(self.writes == expected, 'initialisation vGIC et minuteur')

    def verify_guest(self):
        super().verify_guest()
        self.check_alias(True)
        self.check_vgic()
        require(self.init_reads == [*READS, ELRSR], 'registre de liste libre non vérifié')
        for hook in self.init_hooks:
            self.vm.hook_del(hook)
        print('hv_start → fenêtre ADT hôte → hv_enter_guest')


if __name__ == '__main__':
    main(stage2=Start)
