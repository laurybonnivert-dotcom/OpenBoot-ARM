"""Mu en mémoire, fenêtres hautes de m1n1 et MADT T6040 inchangée."""
import signal

import test_hv_dist as d
from test_window_auto import SYNC42
from mu_boot import BASE, require
from mu_handoff import ENTER, HOST, main
from mu_start import START
from mu_volume import GIC36, GIC42, GICC42


class High(d.Dist):
    profile = SYNC42
    high = True
    vbase = HOST+0xbae518
    adt_count = HOST+0x121940
    id_sites = {BASE+0x12284: (0xd5380700, 7), 0x9fd8deeac: (0xd5380400, 4)}
    dist_base, gicc_base = GIC42[0], GICC42
    init_sites = (0x18068, 0x55d1c, 0x5e590, 0x5ad70, 0x5b7ac, 0x3d87c, 0x1ccd0,
                  0x2c29c, 0x2ccd4, 0x18168, 0x181a0, 0x181a8, 0x181b8, 0x3e440,
                  0x6a628, 0x3ee58, 0x3f018, 0x42460, 0x1f074, 0x182ec)
    bind, irq, fiq, iar, eoi, panic = 0x44140, 0x23520, 0x238c0, 0x41c48, 0x41f44, 0x3d350
    trace_points = (START, bind, ENTER, d.t.SYNC, irq, fiq, iar, eoi, 0x784c,
                    0x7480, 0x7500, panic, 0x18dec, 0x1db00)

    def enable(self):
        for addr in (*GIC36, 0xf30000000, *GIC42, GICC42):
            require(not self.leaf(addr), f'accès direct à {addr:#x}')
        self.vm.mem_map(self.dist_base, 0x10000)
        self.frames = []
        super().enable()

    def trace(self, vm, pc, size, user):
        if pc == HOST+d.t.SYNC:
            offset = vm.cpr_read(3, 4, 6, 0, 0)-GIC42[1]
            if 0 <= offset < 12*0x20000:
                require(offset % 0x20000 == 8, 'registre GICR inattendu')
                self.frames.append(offset // 0x20000)
                return
        super().trace(vm, pc, size, user)

    def verify_guest(self):
        super().verify_guest()
        require(self.frames == list(range(12)), 'découverte GICR incomplète')
        print('GICR_TYPER', len(self.frames))


class Shell(d.Shell):
    init_lr, enable_vi = 0x4141c, 0x41490
    flags = ('-DOB_DIST', '-DOB_GIC42')


if __name__ == '__main__':
    for mode in ('absent', 'normal', 'delay'):
        signal.alarm(70)
        option = '--irq-dist42-delay' if mode == 'delay' else '--irq-dist42'
        main(stage2=High, probe_args=(option,), startup=d.t.COMMANDS, shared=d.t.Shared(),
             console_factory=lambda stage, ref, image: Shell(stage, mode))
        signal.alarm(0)
        print('Plan haut', mode, 'OK')
