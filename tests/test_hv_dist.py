"""Distributeur de Mu piégé en EL2, PPI privé et SPI de niveau."""
import signal

import test_hv_timer as t
from test_window_smp import DIST, Tables
from mu_boot import GIC36, require, uni
from mu_handoff import ENTER, HOST, main
from mu_start import START, X0

GICD = GIC36[0]


class Dist(t.Timed):
    profile = DIST
    dist_base = GICD
    map_gicd = False
    get_leaf = Tables.get_leaf
    init_sites = (0x18068, 0x55cd4, 0x5e548, 0x5ad28, 0x5b764, 0x3d830, 0x1ccd0,
                  0x2c250, 0x2cc88, 0x18168, 0x181a0, 0x181a8, 0x181b8, 0x3e3f4,
                  0x6a5e0, 0x3ee0c, 0x3efcc, 0x42420, 0x1f074, 0x182ec)
    bind, irq, fiq, iar, eoi, panic = 0x440f8, 0x234d4, 0x23874, 0x41c08, 0x41f04, 0x3d304
    trace_points = (START, bind, ENTER, t.SYNC, irq, fiq, iar, eoi, 0x784c,
                    0x7480, 0x7500, panic, 0x18dec, 0x1db00)

    def enable(self):
        require(not self.leaf(self.dist_base), 'accès direct au distributeur')
        self.backing = self.vm.mem_read(self.dist_base, 4096)
        self.dist = []
        self.spi_writes = []
        super().enable()

    def trace(self, vm, pc, size, user):
        if pc == HOST+t.SYNC:
            off = vm.cpr_read(3, 4, 6, 0, 0)-self.dist_base
            if 0 <= off < 4096:
                esr = vm.cpr_read(3, 4, 5, 2, 0)
                require(vm.reg_read(t.PS) & 31 == 9 and esr >> 26 == 0x24, 'GICD hors EL2')
                write = bool(esr & 64)
                self.dist.append((off, write))
                enable = 0x100 + 4*(self.spi//32)
                if write and off in (enable, enable+0x80):
                    rt = (esr >> 16) & 31
                    if rt < 29 and vm.reg_read(X0+rt) & (1 << (self.spi % 32)):
                        if off == enable or self.spi_writes:
                            self.spi_writes.append(off == enable)
                return
        super().trace(vm, pc, size, user)

    def verify_guest(self):
        super().verify_guest()
        require(self.vm.mem_read(self.dist_base, 4096) == self.backing, 'écriture GICD en RAM')
        require((4, False) in self.dist and (0, True) in self.dist and
                (0x400 + 4*(self.spi//4), True) in self.dist, 'initialisation GICD')
        print('Accès GICD du primaire', len(self.dist))


class Shell(t.TimerShell):
    watch_enable = False
    init_lr, enable_vi, end = 0x413dc, 0x41450, t.PROBE+0x58
    flags = ('-DOB_DIST',)

    def __init__(self, stage, mode):
        super().__init__(stage, mode)
        self.enables = stage.spi_writes

    def prepare_secondary(self, slot):
        vm, slot, events = super().prepare_secondary(slot)

        def masked(cpu, pc, size, data):
            require(events == [HOST+self.stage.fiq] and not cpu.cpr_read(*t.HCR) & 128 and
                    not any(cpu.cpr_read(*t.LR, i) for i in range(8)), 'PPI livré sous masque')

        # LDR ICENABLER avant le premier accès en écriture au GICD.
        pc = t.PROBE+0x30
        vm.hook_add(uni.UC_HOOK_CODE, masked, begin=pc, end=pc)
        return vm, slot, events

    def mask(self, vm, access, addr, size, value, user):
        super().mask(vm, access, addr, size, value, user)
        if self.masks == [True, False]:
            require(self.stage.dist[-1] == (0, True), 'démasquage avant GICD_CTLR')
            if self.deliver:
                self.source(vm)

    def expected_masks(self):
        return [True, False] + super().expected_masks() + [True]

    def secondary(self, vm, slot, events):
        result = super().secondary(vm, slot, events)
        require(vm.reg_read(X0+10) == 0 and vm.reg_read(X0+11) == 1 << 17, 'banque PPI')
        return result


if __name__ == '__main__':
    for mode in ('absent', 'normal', 'delay'):
        signal.alarm(60)
        option = '--irq-dist-delay' if mode == 'delay' else '--irq-dist'
        main(stage2=Dist, probe_args=(option,), startup=t.COMMANDS, shared=t.Shared(),
             console_factory=lambda stage, ref, image: Shell(stage, mode))
        signal.alarm(0)
        print('Distributeur', mode, 'OK')
