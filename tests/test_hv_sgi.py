"""SGI du shell vers les douze cœurs en adresses hautes."""
from concurrent.futures import ThreadPoolExecutor
import signal
import struct

import test_hv_gicv3 as g
import test_hv_timer as t
from test_window_ipi import FEATURES, LINK, COUNT
from mu_boot import PASS, require, uni
from mu_handoff import HOST, ERET, main
from mu_start import STARTED, X0
from mu_volume import GIC42

SEND = HOST+0x79e64
ROUTE = HOST+0x5bb00
CONFIG = HOST+0xe10000
SGI1R = (12, 11, 5)


class Stage(g.Gic):
    trace_points = g.Gic.trace_points + (SEND-HOST, ROUTE-HOST)

    def enable(self):
        super().enable()
        self.requests, self.routes = [], []
        self.vm.mem_write(FEATURES, struct.pack('<Q', CONFIG))
        self.vm.mem_write(CONFIG+13, b'\1')

    def trace(self, vm, pc, size, user):
        if pc == ROUTE:
            self.routes.append(vm.reg_read(X0))
            return
        if pc == SEND:
            value = vm.reg_read(X0)
            self.requests.append(value)
            self.dispatch(value)
            return
        super().trace(vm, pc, size, user)

    def after_init(self):
        return [(SGI1R, 0)]*len(self.requests)+[(g.base.IAR, 1), (g.base.EOI, 0)]


class Shell(t.TimerShell):
    guest_source = 'port/sgi_guest.S'
    init_lr, enable_vi, end = g.Shell.init_lr, g.Shell.enable_vi, t.PROBE+0x100
    watch_enable = False

    def __init__(self, stage, live):
        self.live = live
        super().__init__(stage, 'normal')
        stage.arrive = None
        stage.dispatch = self.dispatch
        for cpu, slot, events in self.cores:
            uid = t.SLOTS.index(slot)
            route = (uid // 4 << 16) | (uid % 4)
            require(LINK(self.vm._uch, slot, route, cpu._uch) == 1, 'route Apple')

    def prepare_secondary(self, slot):
        vm, slot, events = super().prepare_secondary(slot)
        t.TICKS(vm._uch, 0)
        uid = t.SLOTS.index(slot)
        vm.reg_write(X0+8, GIC42[1]+uid*0x20000)
        vm.reg_write(X0+9, ((0x87+8*uid) << 24) | (0x47 << 8))
        vm.reg_write(X0+10, 2 if not self.live and uid in (9, 11) else 1)

        def ready(cpu, pc, size, data):
            self.barrier.wait()

        vm.hook_add(uni.UC_HOOK_CODE, ready, begin=t.PROBE+0xc0, end=t.PROBE+0xc0)
        return vm, slot, events

    def acknowledge(self, vm, slot):
        # La dernière lecture explicite doit renvoyer l'identifiant parasite.
        return bool(vm.cpr_read(*t.HCR) & 128)

    def dispatch(self, value):
        if len(self.stage.requests) == 1:
            for slot in t.SLOTS[1:]:
                self.vm.mem_write(STARTED+slot, b'\1')
                self.vm.mem_write(t.GATES+4*slot, struct.pack('<I', 11))
        if self.jobs or (not self.live and value != 0x3000001):
            return
        self.jobs = [self.pool.submit(self.receive, *core) for core in self.cores]
        self.barrier.wait()

    def receive(self, vm, slot, events):
        uid = t.SLOTS.index(slot)
        ids = [5, 7] if not self.live and uid in (9, 11) else [7]
        try:
            vm.emu_start(HOST+ERET, 0, timeout=10000000)
            require(vm.reg_read(t.PC) == self.end and vm.reg_read(t.PS) & 31 == 5, 'retour EL1')
            expect = [HOST+self.stage.fiq]
            for i in ids:
                expect += [t.PROBE+0xa80, HOST+self.stage.iar, i]
            require(events == expect, 'ordre des IRQ')
            priority = 0x80+8*uid
            regs = [vm.reg_read(X0+i) for i in (5, 6, 7, 12, 13, 14, 15, 16, 17)]
            require(regs == [len(ids), 0x507 if len(ids) == 2 else 7,
                             priority + (0x4000 if len(ids) == 2 else 0), 0,
                             (priority << 24) | 0x4000, 0x80, 0xa0, 1023, 0xff], f'GICR {regs}')
            pending = 0 if self.live else (0xa0 if len(ids) == 2 else 0x80)
            require(vm.reg_read(X0+27) == sum(1 << i for i in ids), 'SGI active et redemandée')
            require([vm.reg_read(X0+i) for i in range(18, 24)] ==
                    [pending | 16, pending | 16, pending, sum(1 << i for i in ids), 0, 0],
                    'états pending et active')
            require([COUNT(vm._uch, i) for i in (2, 3, 4)] == [1, 1, 0], 'acquittement IPI')
            require(not vm.cpr_read(*t.HCR) & 128 and
                    not any(vm.cpr_read(*t.LR, i) for i in range(8)), 'SGI résiduelle')
            return len(ids)
        except Exception as exc:
            self.barrier.abort()
            raise RuntimeError(f'CPU {slot}, PC {vm.reg_read(t.PC):#x}, trajet {events[:10]}') from exc

    def run(self, entry):
        with ThreadPoolExecutor(max_workers=11) as self.pool:
            try:
                self.vm.emu_start(entry, 0, timeout=45000000)
                total = sum(job.result() for job in self.jobs)
                require(self.tx.endswith(t.PROMPT) and self.tx.count(PASS) == 1 and
                        self.tx.count(b'OB_SGI_OK\r\n') == 1, 'sonde SGI de Mu')
            except Exception:
                self.barrier.abort()
                raise
        targeted = [] if self.live else [0x10502000a]*2
        require(self.stage.requests == [0x5000000, 0x5040001, 0x100005000001]+targeted+
                [0x10007000000, 0x3000001], 'requêtes SGI1R')
        routes = ([] if self.live else [11, 13]*2)+list(t.SLOTS[1:])
        require(self.stage.routes == routes and COUNT(self.vm._uch, 0) == len(routes)
                and COUNT(self.vm._uch, 1) == 0, 'routage matériel')
        require(total == (11 if self.live else 13) and self.stage.steps.count(('EOI', 3)) == 1
                and not self.acks and not self.stage.deadlines, 'livraison SGI')
        print('SGI distantes', total, 'locale 1, envois IPI', len(routes))


if __name__ == '__main__':
    for live in (False, True):
        signal.alarm(75)
        main(stage2=Stage, probe_args=('--sgi-live' if live else '--sgi',),
             startup=t.COMMANDS, shared=t.Shared(),
             console_factory=lambda stage, ref, image: Shell(stage, live))
        signal.alarm(0)
        print('SGI', 'en exécution' if live else 'en attente', 'OK')
