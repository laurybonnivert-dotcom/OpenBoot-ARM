"""Faire passer la faute ADT de Mu par hv_exc_sync et hv_handle_dabort de m1n1."""
import struct

from mu_layout import site
from mu_boot import arm, require, uni
from mu_handoff import HOST, LAB, main
from mu_remap import Remap
from mu_retry import (BRANCH, DISPATCH, FAULT_PC, HANDLER, RETURN, VECTOR,
                      bl, compile_handler, load_handler)

# Décalages du binaire vérifié dans load_host. Les symboles ELF ont un biais de 0x4000.
CALL_ABORT, ABORT = HOST+site(0x1ffb4), HOST+site(0x1d684)
PROXY, EXIT = HOST+site(0x1f06c), HOST+site(0x22d18)
BHL, IN_GUEST = HOST+site(0xf6e40), HOST+site(0x109540)
UNLOCKED = (-1, 0)
LOCKED = (0, 1)
VPIDR = (3, 4, 0, 0, 0)
GUEST_MIDR = 0x411fd070  # Identifiant du Cortex-A57 du banc Mu
PMCR, TIMER = 0xd539f008, 0xd53df168
SCTLR, PHYS, VIRT = 0xd53d1008, 0xd53de229, 0xd53de328
READ_BIT = 1 << 21
# Liste fermée des instructions système absentes du modèle MAX dans ce chemin.
REG_SITES = {0x1d108: SCTLR, 0x1d6c8: SCTLR, 0x1ff5c: PMCR, 0x1ff90: PMCR ^ READ_BIT,
        0x205e8: PHYS, 0x20740: TIMER, 0x20748: TIMER ^ READ_BIT, 0x208fc: VIRT,
        0x20a6c: TIMER, 0x20a74: TIMER ^ READ_BIT, 0x22d38: PMCR, 0x22d60: PMCR ^ READ_BIT}
REGS = {site(pc): op for pc, op in REG_SITES.items()}


def u64(vm, addr):
    return struct.unpack('<Q', vm.mem_read(addr, 8))[0]


def check_lock(vm, locked, mask=1):
    require(u64(vm, IN_GUEST) == (0 if locked else mask), 'masque des CPU invités')
    require(struct.unpack('<qi', vm.mem_read(BHL, 12)) == (LOCKED if locked else UNLOCKED),
            'verrou hyperviseur')


class Host:
    def __init__(self, vm, code=None, *, target=ABORT, extra_regs=None, seed_guest=True, profile=LAB):
        self.shadow = {PMCR: 1, TIMER: 0}
        self.hooks = []
        self.seen = set()
        require(vm.mem_read(BRANCH, 4) == bl(DISPATCH), 'vecteur hv_exc_sync')
        require(vm.mem_read(CALL_ABORT, 4) == bl(target, CALL_ABORT), 'appel hv_handle_dabort')
        require(vm.mem_read(HOST+0x78a4, 4) == struct.pack('<I', 0xd500409f), 'PAN absent')
        for offset, opcode in {**REGS, **(extra_regs or {})}.items():
            pc = HOST+offset
            require(vm.mem_read(pc, 4) == struct.pack('<I', opcode), 'instruction système inattendue')
            self.hooks.append(vm.hook_add(uni.UC_HOOK_CODE, self.system, opcode, begin=pc, end=pc))
        for pc in (HOST+profile.debug, HOST+profile.kick):
            self.hooks.append(vm.hook_add(uni.UC_HOOK_CODE, self.quiet, begin=pc, end=pc))
        if code is not None:
            require(target == ABORT, 'double installation du gestionnaire')
            load_handler(vm, code)
            vm.mem_write(CALL_ABORT, bl(HANDLER, CALL_ABORT))
        vm.cpr_write(3, 4, 12, 0, 0, VECTOR)
        vm.cpr_write(*VPIDR, GUEST_MIDR)
        if seed_guest:
            vm.mem_write(IN_GUEST, struct.pack('<Q', 1))
            check_lock(vm, False)

    def system(self, vm, pc, size, op):
        require(vm.reg_read(arm.UC_ARM64_REG_PSTATE) & 15 == 9, 'registre hors EL2')
        self.seen.add(pc-HOST)
        reg = arm.UC_ARM64_REG_X0+(op & 31)
        if op == SCTLR:
            vm.reg_write(reg, vm.cpr_read(3, 0, 1, 0, 0))
        elif op in (PHYS, VIRT):
            vm.reg_write(reg, 0)  # minuteurs au repos pendant PrePi
        elif op & READ_BIT:
            vm.reg_write(reg, self.shadow[op])
        else:
            self.shadow[op ^ READ_BIT] = vm.reg_read(reg)
        vm.reg_write(arm.UC_ARM64_REG_PC, pc+4)

    def quiet(self, vm, pc, size, data):
        require(vm.reg_read(arm.UC_ARM64_REG_PSTATE) & 15 == 9, 'console hors EL2')
        # La console physique de m1n1 n’est pas initialisée.
        vm.reg_write(arm.UC_ARM64_REG_PC, vm.reg_read(arm.UC_ARM64_REG_LR))


class Sync(Remap):
    trace_prefix = 'sync.'
    final_mask = 1
    cpu_model = arm.UC_CPU_ARM64_MAX

    def install_handler(self):
        self.host = Host(self.vm, compile_handler(remap=True, dabort=ABORT))

    def route(self):
        return [(DISPATCH, 0, ())] + super().route() + [
            (ABORT, 2, ()), (CALL_ABORT+4, 2, (1,)), (EXIT, 2, ())]

    def observe(self, vm, pc, size, data):
        super().observe(vm, pc, size, data)
        if pc == DISPATCH:
            check_lock(vm, False)
            self.ctx = vm.reg_read(arm.UC_ARM64_REG_X0)
        elif pc in (self.handler, ABORT, CALL_ABORT+4, EXIT):
            check_lock(vm, True)
            if pc in (self.handler, ABORT):
                require(self.host.shadow[PMCR] == 0, 'compteurs PMU actifs dans le gestionnaire')
            if pc != CALL_ABORT+4:
                require(vm.reg_read(arm.UC_ARM64_REG_X0) == self.ctx, 'pointeur de contexte')
            expected = FAULT_PC-4 if pc == CALL_ABORT+4 else FAULT_PC
            require(u64(vm, self.ctx+0x108) == expected, 'ELR du contexte m1n1')
        elif pc == RETURN:
            check_lock(vm, False)
            require(vm.cpr_read(3, 4, 4, 0, 1) == FAULT_PC, 'ELR final')
            require(self.host.shadow == {PMCR: 1, TIMER: 3}, 'restauration PMU et minuteurs')

    def verify_guest(self):
        super().verify_guest()
        require(self.host.seen == REGS.keys(), 'chemin des registres EL2 incomplet')
        for hook in self.host.hooks:
            self.vm.hook_del(hook)
        check_lock(self.vm, False, self.final_mask)
        print('hv_exc_sync → verrou → réparation → hv_handle_dabort → ELR vérifié → déverrouillage')


if __name__ == '__main__':
    main(stage2=Sync)
