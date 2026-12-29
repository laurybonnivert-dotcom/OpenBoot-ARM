"""Mu lit ICC depuis sa sonde. Onze invités traitent le PPI par MRS/MSR."""
import signal
import threading

import test_hv_high as base
import test_hv_timer as t
from test_window_ipi import IPI
from mu_boot import require, uni
from mu_handoff import ENTER, HOST, main
from mu_start import START, X0

ESR = (3, 4, 5, 2, 0)
PMR, RPR = (4, 6, 0), (12, 11, 3)
IAR, EOI, BPR, CTLR, SRE, GROUP = [(12, 12, i) for i in (0, 1, 3, 4, 5, 7)]


def decode(vm):
    esr = vm.cpr_read(*ESR)
    require(vm.reg_read(t.PS) & 31 == 9 and esr >> 26 == 0x18 and
            (esr >> 20) & 3 == 3 and not (esr >> 14) & 7, 'syndrome ICC')
    return ((esr >> 10) & 15, (esr >> 1) & 15, (esr >> 17) & 7), esr & 1


class System(base.High):
    profile = IPI
    vbase = HOST+0xbae520
    init_sites = (0x18068, 0x56020, 0x5e894, 0x5b074, 0x5bab0, 0x3da74, 0x1ccd0,
                  0x2c494, 0x2cecc, 0x18168, 0x181a0, 0x181a8, 0x181b8, 0x3e638,
                  0x6a92c, 0x3f050, 0x3f210, 0x42784, 0x1f074, 0x182ec)
    bind, irq, fiq, iar, eoi, panic = 0x44444, 0x23674, 0x23a14, 0x41fd4, 0x42334, 0x3d548
    trace_points = (START, bind, ENTER, t.SYNC, irq, fiq, iar, eoi, 0x784c,
                    0x7480, 0x7500, panic, 0x18dec, 0x1db00)

    def enable(self):
        self.icc = []
        super().enable()

    def trace(self, vm, pc, size, user):
        if pc == HOST+t.SYNC and vm.cpr_read(*ESR) >> 26 == 0x18:
            access = decode(vm)
            if access == (GROUP, 0) and self.icc[-1:] == [access]:
                pending = [vm.cpr_read(*t.LR, i) for i in range(8)]
                require(not vm.cpr_read(*t.HCR) & 128 and
                        [v & 0xffff for v in pending if v >> 62 == 1] == [t.TIMER, self.spi],
                        'groupe primaire réactivé sans les deux interruptions')
            self.icc.append(access)
            return
        super().trace(vm, pc, size, user)

    def verify_guest(self):
        super().verify_guest()
        expected = [(reg, 1) for reg in (SRE, PMR, GROUP, RPR)]
        if self.delay_group:
            expected.extend([(GROUP, 0), (GROUP, 0)])
        require(self.icc == expected, 'sonde ICC Mu')


class Shell(base.Shell):
    init_lr, enable_vi, end = 0x4161c, 0x41690, t.PROBE+0x100
    guest_source = 'port/icc_guest.S'
    pmr_mask = 0xf8
    delay_accesses = ()

    def __init__(self, stage, mode):
        stage.delay_group = mode == 'delay'
        self.mixed = threading.Barrier(11, timeout=4)
        self.traps = {}
        self.masked_reads = {}
        super().__init__(stage, mode)

    def prepare_secondary(self, slot):
        vm, slot, events = t.TimerShell.prepare_secondary(self, slot)
        self.traps[slot] = []
        self.masked_reads[slot] = 0

        def observe(cpu, pc, size, data):
            if pc == HOST+t.SYNC:
                if cpu.cpr_read(*ESR) >> 26 == 0x18:
                    self.traps[slot].append(decode(cpu))
                return
            require(events == [HOST+self.stage.fiq] and
                    bool(cpu.cpr_read(*t.HCR) & 128) == bool((0xff-slot) & 1), 'masque local')
            self.mixed.wait()

        for pc in (HOST+t.SYNC, t.PROBE+0x80):
            vm.hook_add(uni.UC_HOOK_CODE, observe, begin=pc, end=pc)
        return vm, slot, events

    def acknowledge(self, vm, slot):
        if self.masked_reads[slot] < 2:
            lr = vm.cpr_read(*t.LR, 0)
            require(not vm.cpr_read(*t.HCR) & 128 and lr >> 62 == 1 and
                    lr & 0xffff == t.TIMER, 'perte ou livraison sous masque')
            self.masked_reads[slot] += 1
            return False
        return super().acknowledge(vm, slot)

    def secondary(self, vm, slot, events):
        result = super().secondary(vm, slot, events)
        require([vm.reg_read(X0+i) for i in range(12, 21)] ==
                [1, 0x400, 0, (0xff-slot) & 1, 1, 0x80, 0xff, 1023, 1023], 'valeurs ICC')
        require(self.traps[slot] == [
            (SRE, 0), (SRE, 1), (CTLR, 0), (BPR, 0), (PMR, 0), (CTLR, 1), (BPR, 1),
            (GROUP, 0), (GROUP, 1), (GROUP, 0), (IAR, 1), (EOI, 0), (PMR, 0),
            (GROUP, 0), (GROUP, 1), (IAR, 1), (PMR, 0), (PMR, 1), (IAR, 1),
            (RPR, 1), (EOI, 0), (RPR, 1)], 'séquence ICC')
        return result


if __name__ == '__main__':
    for mode in ('absent', 'normal', 'delay'):
        signal.alarm(70)
        option = '--irq-dist42-icc-delay' if mode == 'delay' else '--irq-dist42-icc'
        main(stage2=System, probe_args=(option,), startup=t.COMMANDS, shared=t.Shared(),
             console_factory=lambda stage, ref, image: Shell(stage, mode))
        signal.alarm(0)
        print('ICC', mode, 'OK')
