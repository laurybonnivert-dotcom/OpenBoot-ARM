"""Changer la traduction de boot_args pendant la lecture de l’ADT par PrePi."""
import struct

from mu_boot import ADT, ARGS, BASE, FB, arm, require, uni
from mu_handoff import HOST, call, main
from mu_retry import Retry, SYNC, WINDOW, status
from mu_stage2 import ADT_PAGE, PAGE, TRANSLATE

NEW_ARGS = ADT_PAGE+PAGE
TLBI = HOST+SYNC+8
READ_FB = BASE+0xd6a8


class Remap(Retry):
    trace_prefix = 'remap.'
    remap = True

    def operations(self):
        return [(HOST+WINDOW, (ARGS, 0)), (HOST+SYNC, (1,)), (TLBI, ()),
                (HOST+WINDOW, (ARGS, NEW_ARGS)), (HOST+SYNC, (0,)),
                (HOST+WINDOW, (ADT, ADT_PAGE)), (HOST+SYNC, (0,))]

    def activate_guest(self):
        vm = self.vm
        require(vm.mem_read(TLBI, 4) == struct.pack('<I', 0xd50c83df), 'TLBI inattendu')
        require(vm.mem_read(READ_FB, 4) == struct.pack('<I', 0xf9401668), 'lecture vidéo inattendue')
        self.map(ARGS, ARGS, PAGE)
        require(self.leaf(ARGS) == (ARGS | 0x7ff, 14), 'page boot_args initiale')
        require(call(vm, TRANSLATE, NEW_ARGS) == 0, 'copie accessible directement')
        require(self.snapshot() == self.maps, 'journal après scission')
        vm.mem_map(NEW_ARGS, PAGE)
        # La copie de destination contient la vraie base vidéo du banc. Le témoin
        # diffère uniquement à cet emplacement, lu par Mu après le retour EL2.
        self.new = bytes(vm.mem_read(ARGS, PAGE))
        require(struct.unpack_from('<Q', self.new, 40)[0] == FB, 'base vidéo initiale')
        vm.mem_write(NEW_ARGS, self.new)
        vm.mem_write(ARGS+40, struct.pack('<Q', FB+PAGE))
        self.old = bytes(vm.mem_read(ARGS, PAGE))
        self.reads = []
        super().activate_guest()
        for base in (ARGS, NEW_ARGS):
            self.h.append(vm.hook_add(uni.UC_HOOK_MEM_READ, self.read, begin=base, end=base+PAGE-1))
        self.h.append(vm.hook_add(uni.UC_HOOK_CODE, self.loaded, begin=READ_FB+4, end=READ_FB+4))
        self.loaded_fb = False

    def read(self, vm, access, addr, size, value, data):
        if vm.reg_read(arm.UC_ARM64_REG_PSTATE) & 0x1f == 5:
            require(len(self.reads) < 100, 'lectures boot_args excessives')
            self.reads.append((self.progress(), addr, size))

    def loaded(self, vm, pc, size, data):
        require(not self.loaded_fb and vm.reg_read(arm.UC_ARM64_REG_X8) == FB, 'ancienne base vidéo')
        require(self.reads[-1] == (2, NEW_ARGS+40, 8), 'lecture vidéo hors nouvelle page')
        self.loaded_fb = True

    def verify_guest(self):
        super().verify_guest()
        require(self.loaded_fb and (0, ARGS+16, 8) in self.reads and
                (2, NEW_ARGS+16, 8) in self.reads, 'relecture de la même adresse absente')
        for state, addr, size in self.reads:
            base = {0: ARGS, 2: NEW_ARGS}[state]
            require(base <= addr and addr+size <= base+PAGE, 'traduction périmée')
        require(self.vm.mem_read(ARGS, PAGE) == self.old, 'ancienne page modifiée')
        require(self.vm.mem_read(NEW_ARGS, PAGE) == self.new, 'nouvelle page modifiée')
        print('boot_args → retrait → TLBI → nouvelle page → lecture vidéo vérifiée')


if __name__ == '__main__':
    main(stage2=Remap)
