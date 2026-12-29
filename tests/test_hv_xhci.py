"""Commande xHCI de Mu, événement DMA et SPI de laboratoire via m1n1."""
import hashlib
import signal
import struct

import test_hv_gicv3 as g
from mu_boot import END, require
from mu_handoff import main
from mu_stage2 import PAGE
from mu_xhci import BASE, Controller


class Stage(g.Gic):
    trace_prefix = 'mu-xhci.'
    spi = 857
    profile = g.Profile('audit/t6040-xhci.sha256', 0x8fc70, 0x951d8, 0x5bd80, 0x4559c,
                        0x657ac, 0x6ca58, 0x61814, 0x482c8)
    init_sites = (0x18068, 0x55fb8, 0x5e82c, 0x5b00c, 0x5ba48, 0x3db2c, 0x1ccd0,
                  0x2c54c, 0x2cf84, 0x18168, 0x181a0, 0x181a8, 0x181b8, 0x3e6f0,
                  0x6a8c4, 0x3f108, 0x3f2c8, 0x42834, 0x1f074, 0x182ec)

    def configure_acpi(self, rsdp, expected):
        # live_tables a déjà contrôlé tailles, signatures, unicité et sommes.
        read = self.vm.mem_read
        xsdt = int.from_bytes(read(rsdp+24, 8), 'little')
        size = int.from_bytes(read(xsdt+4, 4), 'little')
        fadt, = [a for a, in struct.iter_unpack('<Q', read(xsdt+36, size-36))
                 if read(a, 4) == b'FACP']
        address = int.from_bytes(read(fadt+140, 8), 'little')
        dsdt = bytes(read(address, 1882))
        require(hashlib.sha256(dsdt).hexdigest() ==
                'e248059bcdc869d2a28ac2a980e2d7ccc95ccb3b835122b716d645baa631c1d6',
                'DSDT native attendue')
        start = dsdt.index(b'XHC1')-4
        device = dsdt[start:start+106]
        memory = struct.pack('<QQQQQ', 0, BASE, BASE+0xfffff, 0, 0x100000)
        irq = bytes.fromhex('8906000101')+struct.pack('<I', self.spi)
        require(memory+irq in device and device.endswith(bytes.fromhex('14095f53544100a40a0f')),
                'ressources ou statut XHC1')
        print('XHC1 actif', hex(BASE), 'SPI', self.spi)
        return {**expected, b'DSDT': dsdt}

    def build(self):
        super().build()
        require(not self.leaf(BASE), 'fenêtre USB occupée')
        self.map(BASE, BASE, PAGE)
        require(self.snapshot() == self.maps, 'fenêtre xHCI absente du journal')


class Shell(g.Shell):
    hw_irq = 857
    controller = Controller

    def __init__(self, stage, mode):
        super().__init__(stage, mode)
        self.edges = []
        self.device = self.controller(self.vm, END-0x10000000, END, self.line)
        self.vm.mmio_map(BASE, PAGE, self.device.read, None, self.device.write, None)

    def source(self, vm):
        # Le banc GICv3 de référence déclenche ici une IRQ à l'ouverture du GICD.
        # Attendre le signal du contrôleur après la commande de l'invité.
        require(not self.edges, 'ouverture GICD tardive')

    def line(self, level):
        self.edges.append(level)
        if level:
            require(self.deliver and self.edges == [True] and self.masks == [True, False]
                    and self.device.used == 1, 'source USB prématurée ou répétée')
            super().source(self.vm)
        else:
            require(self.acks == 1 and self.masks[-1], 'acquittement USB hors ISR')

    def verify_probe(self):
        super().verify_probe()
        require(self.edges == ([True, False] if self.deliver else []), 'niveau xHCI')
        require(not self.device.used and not self.device.level, 'reset incomplet')
        print('xHCI No-Op, mode', self.mode, 'transitions', self.edges, 'AIC', self.acks)


if __name__ == '__main__':
    for mode in ('normal', 'delay', 'absent'):
        signal.alarm(75)
        option = {'normal': '--xhci', 'delay': '--xhci-delay', 'absent': '--xhci-masked'}[mode]
        main(stage2=Stage, probe_args=(option,), startup=g.t.COMMANDS, shared=g.t.Shared(),
             console_factory=lambda stage, ref, image: Shell(stage, mode))
        signal.alarm(0)
