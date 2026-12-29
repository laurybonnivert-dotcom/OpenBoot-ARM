"""Traduction de second niveau par m1n1 sur le banc Mu, en RAM émulée."""
import os
import struct

from mu_layout import sites
from mu_boot import ADT, END, GIC36, PCI, RAM, UART, arm, map_ram, require, uni
from mu_handoff import HOST, LAB, RESULT, call, main

# Offsets de la même image de laboratoire contrôlée par mu_handoff.load_host.
INIT, MAP, LEAF, TRANSLATE = sites(0x1c854, 0x1cd1c, 0x1d33c, 0x1d40c)
PAGE, BLOCK = 0x4000, 0x2000000
POOL, LIMIT = HOST+0x1000000, HOST+0x1400000
LOW, LENGTH = 0x100000, 0x3ff00000
# NT utilise aussi la RAM haute qui servait de stockage à la fenêtre basse.
# L'isoler après la banque du guest, hors de ses IPA en identité.
BACKING = END+LOW if os.environ.get('OB_UC_WINPE') == '1' else 0x8a0100000
LOW_END = LOW+LENGTH
LOW_TAIL = BACKING+LENGTH-BLOCK
ADT_PAGE = 0x840000000  # destination synthétique distincte de l’adresse invitée
HCR = (3, 4, 1, 1, 0)
VTCR = (3, 4, 2, 1, 2)
VTTBR = (3, 4, 2, 1, 0)


class Stage2:
    profile = LAB
    pt_init, map_hw, get_leaf, translate = INIT, MAP, LEAF, TRANSLATE
    map_gicc = True
    map_gicd = True
    high = False
    translation_ready = False
    guest_hcr = (1 << 31) | 1

    def __init__(self, vm):
        self.vm = vm
        self.cursor = POOL
        self.maps = []
        map_ram(vm, POOL, LIMIT-POOL)
        # L’allocateur et la console de l’hôte m1n1 ne sont pas initialisés.
        self.hooks = [vm.hook_add(uni.UC_HOOK_CODE, self.service, begin=HOST+f, end=HOST+f)
                      for f in (self.profile.alloc, self.profile.debug)]
        self.initialize()

    def initialize(self):
        call(self.vm, self.pt_init)
        self.check_registers(False)

    def service(self, vm, address, size, data):
        if address == HOST+self.profile.alloc:
            require(vm.reg_read(arm.UC_ARM64_REG_X0) == vm.reg_read(arm.UC_ARM64_REG_X1) == PAGE,
                    'taille ou alignement de table')
            require(self.cursor+PAGE <= LIMIT, 'réserve de tables épuisée')
            vm.reg_write(arm.UC_ARM64_REG_X0, self.cursor)
            self.cursor += PAGE
        vm.reg_write(arm.UC_ARM64_REG_PC, vm.reg_read(arm.UC_ARM64_REG_LR))

    def check_registers(self, enabled):
        # Cortex-A57 du banc, 44 bits, niveau initial L1 et granule de 16 Kio.
        require(self.vm.cpr_read(*VTCR) == 0x4b594, 'VTCR_EL2')
        require(self.vm.cpr_read(*VTTBR) == POOL, 'VTTBR_EL2')
        expected = self.guest_hcr if enabled else 1 << 31
        actual = self.vm.cpr_read(*HCR)
        require(actual == expected, f'HCR_EL2 {actual:#x} attendu {expected:#x}')

    def map(self, ipa, pa, length):
        require(self.hooks and length > 0 and min(ipa, pa) >= 0 and
                max(ipa, pa)+length <= 1 << 44 and (ipa | pa | length) % PAGE == 0,
                'plage stage 2 invalide')
        require(call(self.vm, self.map_hw, ipa, pa, length) == 0, 'hv_map_hw')
        # Le journal amont conserve les attributs [10:2] via PTE_TARGET_MASK_L4.
        # Contrôler ce format brut séparément de la résolution par hv_ipa_to_pa.
        self.maps.append((ipa, pa | 0x7fc, length, 1, 1))

    def snapshot(self):
        # Structure hv_stage2_mapping de 40 octets, enregistrement par m1n1.
        require(call(self.vm, self.profile.snapshot, RESULT, 128, RESULT+0x1800) == 1, 'journal stage 2')
        n, = struct.unpack('<Q', self.vm.mem_read(RESULT+0x1800, 8))
        require(n <= 128, 'taille du journal stage 2')
        return list(struct.iter_unpack('<4QI4x', self.vm.mem_read(RESULT, n*40)))

    def leaf(self, ipa):
        if not call(self.vm, self.get_leaf, ipa, RESULT, RESULT+8):
            return None
        return struct.unpack('<QB', self.vm.mem_read(RESULT, 9))

    def build(self):
        vm = self.vm
        # Plan de RAM du profil assisté. Les zones inutilisées restent sans
        # pages physiques dans Unicorn. Seul le dernier bloc bas sert à Mu.
        vm.mem_unmap(LOW_END-BLOCK, BLOCK)
        map_ram(vm, LOW_TAIL, BLOCK)
        map_ram(vm, ADT_PAGE, PAGE)
        self.map(RAM, RAM, END-RAM)
        self.map(LOW, BACKING, LENGTH)
        for start, length in [(UART, PAGE), (0x300000000, PAGE), (PCI, 0x100000),
                              (GIC36[0], 0x10000), (GIC36[1], 12*0x20000), (0xf30000000, 0x10000)]:
            if self.high and start in GIC36:
                continue
            if not self.map_gicd and start == GIC36[0]:
                continue
            if self.map_gicc or start != 0xf30000000:
                self.map(start, start, length)
        # Scinder un bloc L2 en pages L3 et rediriger uniquement la première page ADT.
        self.map(ADT, ADT_PAGE, PAGE)
        require(self.snapshot() == self.maps, 'journal de m1n1 incohérent')
        for ipa, pa in [(LOW-1, 0), (LOW, BACKING), (LOW_END-1, BACKING+LENGTH-1),
                        (LOW_END, 0), (ADT-1, ADT-1), (ADT+3, ADT_PAGE+3),
                        (ADT+PAGE, ADT+PAGE), (ADT_PAGE, 0)]:
            require(call(vm, self.translate, ipa) == pa, f'traduction IPA {ipa:#x}')
        require(self.leaf(ADT) == (ADT_PAGE | 0x7ff, 14), 'page ADT')
        require(self.leaf(LOW_END-1) == (LOW_TAIL | 0x7fd, 25), 'bloc bas')

    def enable(self):
        self.check_registers(self.translation_ready)
        for hook in self.hooks:
            self.vm.hook_del(hook)
        self.hooks.clear()
        if not self.translation_ready:
            self.vm.cpr_write(*HCR, self.guest_hcr)
        self.vm.ctl_flush_tb()
        self.check_registers(True)

    def activate_guest(self):
        # mem_read et mem_write de l’hôte utilisent directement les PA.
        page = bytes(self.vm.mem_read(ADT, PAGE))
        require(any(page), 'ADT absent')
        self.vm.mem_write(ADT_PAGE, page)
        self.vm.mem_write(ADT, bytes(PAGE))
        self.enable()

    def verify_guest(self):
        self.check_registers(True)
        require(not any(self.vm.mem_read(ADT, PAGE)), 'copie ADT à l’adresse identité')
        require(any(self.vm.mem_read(ADT_PAGE, PAGE)), 'page ADT traduite vide')
        require(any(self.vm.mem_read(LOW_TAIL, BLOCK)), 'aucune écriture dans la fenêtre basse')
        print('Stage 2 actif, ADT redirigé, fenêtre basse utilisée,', len(self.maps), 'opérations m1n1')


if __name__ == '__main__':
    main(stage2=Stage2)
