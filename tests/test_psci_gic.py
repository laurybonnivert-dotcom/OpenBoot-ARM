"""PSCI, PPI et SGI simultanés pendant le calcul du shell Mu."""
import os
import signal
import struct
import sys
import threading

if os.environ.get('OB_UC_IPI') != 'multi' or os.environ.get('OB_TIMER_PARK') != '1':
    raise SystemExit('Utiliser OB_UC_IPI=multi OB_TIMER_PARK=1 OB_UC_EL2=timer')
import test_psci_timer as p
import test_hv_gicv3 as g
import test_hv_timer as t
from test_window_ipi import FEATURES, LINK, COUNT
from mu_boot import require
from mu_handoff import HOST, ENTER, Profile, main
from mu_start import START, X0
from mu_sync import u64

CONFIG = HOST+0xe10000
SEND = HOST+0x79e90


class Platform(g.Gic, p.Platform):
    trace_prefix = 'psci-gic.'
    profile = Profile('audit/t6040-multi.sha256', 0x8fc70, 0x951d8, 0x5bdb0, 0x455cc,
                      0x657dc, 0x6ca88, 0x61844, 0x482f8)
    aliases = ((0x20ecc, 0xd53de229), (0x211e0, 0xd53de328))
    fiq_regs = (0x21024, 0x2102c, 0x21350, 0x21358)
    init_sites = (0x18068, 0x55fe8, 0x5e85c, 0x5b03c, 0x5ba78, 0x3db4c, 0x1ccd0,
                  0x2c56c, 0x2cfa4, 0x18168, 0x181a0, 0x181a8, 0x181b8, 0x3e710,
                  0x6a8f4, 0x3f128, 0x3f2e8, 0x42860, 0x1f074, 0x182ec)
    bind, irq, fiq, iar, eoi, panic = 0x44520, 0x23710, 0x23ab0, 0x420b0, 0x42410, 0x3d620
    trace_points = (START, bind, ENTER, t.SYNC, irq, fiq, iar, eoi, 0x784c,
                    0x7480, 0x7500, panic, 0x18dec, 0x1db00)

    def trace(self, vm, pc, size, user):
        if pc == HOST+t.SYNC and vm.cpr_read(*p.ESR) == p.SMC:
            return
        super().trace(vm, pc, size, user)

    def after_init(self):
        return [(g.base.IAR, 1), (g.base.EOI, 0)]*len(self.deadlines)


class Primary(p.Counter):
    fiq, iar, eoi = Platform.fiq, Platform.iar, Platform.eoi


class Mixed:
    def __init__(self, core, client):
        self.core, self.client = core, client
        self.total = self.sent = self.last = self.phase = 0
        self.sgi = []
        self.route = (core.page+0xa80, HOST+Platform.iar, HOST+Platform.eoi)
        p.hook(core.vm, self.observe, *self.route, SEND)

    def observe(self, vm, pc, size, data):
        cpu = self.core.cpu
        require(vm.cpr_read(*t.TPIDR) == self.core.slot, 'mauvaise banque')
        if pc == SEND:
            require(cpu in (1, 2) and vm.reg_read(X0) == (0x105020008 if cpu == 1 else 0x107020008),
                    'destinataire SGI')
            self.sent += 1
            self.client.meet.wait()
            return
        require(pc == self.route[self.phase], f'ordre IRQ CPU {cpu}')
        if self.phase == 0:
            require(vm.reg_read(t.PS) & 0x9f == 0x85 and vm.cpr_read(*t.HCR) & 128, 'vecteur IRQ')
        elif self.phase == 2:
            irq = vm.reg_read(X0)
            active = [v & 0xffff for i in range(8) if (v := vm.cpr_read(*t.LR, i)) >> 62 & 2]
            require(active == [irq], f'EOIR CPU {cpu} {irq} LR {active}')
            if irq == t.TIMER:
                due = vm.cpr_read(*t.CVAL)
                require(self.last < due <= vm.cpr_read(3, 3, 14, 0, 1), 'échéance CNTP')
                self.last = due
                self.total += 1
            else:
                require(cpu == 11 and irq in (5, 7), 'livraison SGI inattendue')
                self.sgi.append(irq)
        self.phase = (self.phase+1) % 3

    def verify(self, vm):
        require(not self.phase and self.total >= 2 and not vm.cpr_read(*t.HCR) & 128
                and not any(vm.cpr_read(*t.LR, i) for i in range(8)), 'IRQ résiduelle')
        require(not u64(vm, self.core.page+248), 'priorité ou INTID invalide')


class Core(p.PeriodicCore):
    def prepare_timer(self, client):
        self.counter = Mixed(self, client)
        client.wire.wait()


class Load(p.TimedLoad):
    primary_counter = Primary
    core_type = Core
    use_gicc = False
    known_dxe = b'009FD46B000'

    def connect(self):
        # context_restore rétablit aussi les routes privées d’Unicorn.
        # Câbler les moteurs une fois restaurés, avant le premier calcul.
        target = self.cores[11]
        for i in (1, 2, 3):
            require(LINK(self.cores[i].vm._uch, target.slot, 0x20003, target.vm._uch) == 1,
                    'liaison IPI vers CPU 11')

    def pulse(self, vm, access, addr, size, value, data):
        if value == 1:
            self.wire = threading.Barrier(11, action=self.connect, timeout=5)
            self.meet = threading.Barrier(2, timeout=4)
            self.epoch = 0
            vm.mem_write(FEATURES, struct.pack('<Q', CONFIG))
            vm.mem_write(CONFIG+13, bytes([1]))
        super().pulse(vm, access, addr, size, value, data)

    def check_sample(self, current):
        super().check_sample(current)
        if self.epoch:
            for i in (1, 2, 3):
                require(u64(self.vm, self.pages[i]+200) == self.epoch, f'phase manquée CPU {i}')
            cycles, phase = divmod(self.epoch, 4)
            n = 2*cycles+max(0, phase-1)
            target = self.pages[11]
            counts = struct.unpack('<2Q', self.vm.mem_read(target+208, 16))
            require(counts == (n, n), f'SGI phase {self.epoch} reçus {counts}')
            pending = u64(self.vm, target+224) & 0xffff
            require(pending == (0xa0 if phase == 1 else 0), f'attente SGI {pending:#x}')
            if phase in (0, 2):
                values = struct.unpack('<3Q', self.vm.mem_read(self.pages[3]+224, 24))
                disabled = 0x20000 if cycles else 0
                require(values == (0x60004000, disabled, 0x200a0), f'GICR distant {values}')
        if self.epoch < self.seconds//4*4:
            self.epoch += 1
            self.vm.mem_write(self.pages[0]+184, struct.pack('<Q', self.epoch))

    def run(self, entry):
        super().run(entry)
        cycles, phase = divmod(self.epoch, 4)
        require(cycles == self.seconds//4 and phase == 0, 'cycle incomplet')
        n = 2*cycles
        for i, c in self.cores.items():
            sent = n if i in (1, 2) else 0
            require(c.counter.sent == sent, 'nombre de demandes')
            require(COUNT(c.vm._uch, 0) == (3*cycles if i == 3 else sent) and not COUNT(c.vm._uch, 1),
                    f'route IPI CPU {i}, compteurs {[COUNT(c.vm._uch, j) for j in range(5)]}')
            require(not COUNT(c.vm._uch, 4), 'IPI résiduelle')
        target = self.cores[11]
        require(4*cycles <= COUNT(target.vm._uch, 3) <= 7*cycles, 'acquittements IPI manquants')
        ids = target.counter.sgi
        require(all(ids[i:i+2] == [5, 7] for i in range(0, 2*n, 4))
                and ids.count(5) == ids.count(7) == n, f'IRQ reçues {ids}')
        print(n, 'paires simultanées, SGI acquittées', len(ids), 'IPI acquittées',
              COUNT(target.vm._uch, 3), 'GICR distant CPU 3 vers 11 OK')


if __name__ == '__main__':
    duration = int(sys.argv.pop(1))
    require(8 <= duration <= 600, 'durée entre 8 et 600 secondes')
    signal.alarm(duration+75)
    main(stage2=Platform, probe_args=('--smp-gic',), shared=p.Shared(), startup=t.COMMANDS,
         console_factory=lambda *args: Load(*args, duration))
    signal.alarm(0)
