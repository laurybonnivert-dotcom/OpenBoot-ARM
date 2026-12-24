"""Sélection de GicV3Dxe par Mu, contrôlée depuis le vecteur EL2."""
import signal

import test_hv_icc as base
from test_hv_dist import Dist
import test_hv_timer as t
from mu_boot import BASE, require
from mu_handoff import ENTER, HOST, Profile, main
from mu_start import START, X0
from mu_volume import GIC42

SGI = Profile('audit/t6040-sgi.sha256', 0x8fc60, 0x951c8, 0x5bd84, 0x455a0,
              0x657b0, 0x6ca5c, 0x61818, 0x482cc)
PFR = (0, 4, 0)


class Gic(base.System):
    profile = SGI
    expected_frames = [0]+list(range(12))
    id_sites = {BASE+0x12284: (0xd5380700, 7)}
    vi_pmr = 0xf8
    init_sites = (0x18068, 0x55fbc, 0x5e830, 0x5b010, 0x5ba4c, 0x3db2c, 0x1ccd0,
                  0x2c54c, 0x2cf84, 0x18168, 0x181a0, 0x181a8, 0x181b8, 0x3e6f0,
                  0x6a8c8, 0x3f108, 0x3f2c8, 0x42834, 0x1f074, 0x182ec)
    bind, irq, fiq, iar, eoi, panic = 0x444f4, 0x236fc, 0x23a9c, 0x42084, 0x423e4, 0x3d600
    trace_points = (START, bind, ENTER, t.SYNC, irq, fiq, iar, eoi, 0x784c,
                    0x7480, 0x7500, panic, 0x18dec, 0x1db00)

    def use_native42(self):
        # PrePi du FD 42 bits épinglé, MRS ID_AA64MMFR0_EL1.
        self.id_sites = {BASE+0x1227c: (0xd5380700, 7)}

    def enable(self):
        self.rd = []
        super().enable()

    def trace(self, vm, pc, size, user):
        if pc == HOST+t.SYNC:
            esr = vm.cpr_read(*base.ESR)
            if esr >> 26 == 0x18:
                self.icc.append(base.decode(vm))
                return
            addr = vm.cpr_read(3, 4, 6, 0, 0)
            off = addr-GIC42[1]
            if 0 <= off < 12*0x20000:
                require(esr >> 26 == 0x24 and vm.reg_read(t.PS) & 31 == 9, 'GICR hors EL2')
                self.rd.append((off, bool(esr & 64)))
                return
            require(0 <= addr-GIC42[0] < 4096, f'accès inattendu {addr:#x}')
            return Dist.trace(self, vm, pc, size, user)
        super().trace(vm, pc, size, user)

    def verify_guest(self):
        Dist.verify_guest(self)
        frames = [off // 0x20000 for off, write in self.rd if off % 0x20000 == 8 and not write]
        require(frames == self.expected_frames, 'découverte GICR du pilote et de la sonde')
        require(not self.gicc and (0x10100, True) in self.rd and (0x10180, True) in self.rd
                and (0x10410, True) in self.rd, 'initialisation privée de Mu')
        init = [(PFR, 1), (base.SRE, 1), (base.SRE, 1), (base.BPR, 0), (base.PMR, 0),
                (base.CTLR, 1), (base.CTLR, 0), (base.GROUP, 0)]
        require(self.icc == init + self.after_init(), f'interface CPU Mu {self.icc[:25]}')
        print('GICv3 GICR', len(self.rd), 'GICC', len(self.gicc), 'système', len(self.icc))

    def after_init(self):
        expected = [(reg, 1) for reg in (base.SRE, base.PMR, base.GROUP, base.RPR)]
        if self.delay_group:
            expected += [(base.GROUP, 0)]*2
        if self.deadlines:
            expected += [(base.IAR, 1), (base.EOI, 0)]*2
        return expected


class Shell(base.Shell):
    flags = ('-DOB_GICV3',)
    init_lr, enable_vi = 0x416d0, 0x41744
    use_gicc = False

    def prepare_secondary(self, slot):
        vm, slot, events = super().prepare_secondary(slot)
        vm.reg_write(X0+8, GIC42[1]+t.SLOTS.index(slot)*0x20000+0x10000)
        return vm, slot, events


if __name__ == '__main__':
    for mode in ('absent', 'normal', 'delay'):
        signal.alarm(70)
        option = '--irq-dist42-v3-delay' if mode == 'delay' else '--irq-dist42-v3'
        main(stage2=Gic, probe_args=(option,), startup=t.COMMANDS, shared=t.Shared(),
             console_factory=lambda stage, ref, image: Shell(stage, mode))
        signal.alarm(0)
        print('GICv3', mode, 'OK')
