"""Une seule machine de hv_start au retour de la sonde EFI. IRQ matérielle simulée."""
import ctypes
import os
import signal
import struct
import sys

sys.path.insert(0, 'scripts')
if os.environ.get('OB_UC_EL2') not in ('irq', 'timer'):
    raise SystemExit('Utiliser OB_UC_EL2=irq et scripts/build-emulator.sh --irq')
from mu_layout import use_rendezvous
use_rendezvous(mixed=True, timer=os.environ.get('OB_UC_EL2') == 'timer')
from mu_boot import COMMANDS, GIC36, PASS, UART, arm, require, uni
from mu_console import PC, PROMPT, PS
from mu_handoff import ENTER, HOST, Profile, REGS, STOP, call, main
from mu_retry import VECTOR
from mu_stage2 import HCR, Stage2
from mu_start import BASE, READS, START, TICK, WRITES, X0, X1, Start
from mu_sync import GUEST_MIDR, VPIDR, check_lock
from unicorn.unicorn_py3.unicorn import uclib

AIC, MMIO = HOST+0xc80000, HOST+0xc90000
SPI, HW = 89, 601
LINE = uclib.uc_ob_irq
LINE.argtypes = [ctypes.c_void_p, ctypes.c_int]
LINE.restype = None
IRQ, IAR, EOI, BIND = 0x23428, 0x419b8, 0x41cb4, 0x43ea8
READY, OK = b'OB_IRQ_READY\r\n', b'OB_IRQ_OK\r\n'


class Native(Start):
    trace_prefix = 'hv-irq.'
    profile = Profile('audit/t6040-hv-irq.sha256', 0x8fc00, 0x95168, 0x5b83c, 0x45058,
                      0x65268, 0x6c514, 0x612d0, 0x47d84)
    pt_init, map_hw, get_leaf, translate = 0x1ccd0, 0x1d198, 0x1d7b8, 0x1d888
    map_gicc = False
    trace_points = (START, BIND, ENTER, 0x7480, IRQ, IAR, EOI, 0x1fe58, 0x784c,
                    0x3d0b8, 0x18dec, 0x1db00)
    guest_hcr = Start.guest_hcr | (1 << 4)  # IMO

    def service(self, vm, pc, size, data):
        require(ENTER not in getattr(self, 'steps', ()), 'appel du banc après hv_enter_guest')
        super().service(vm, pc, size, data)

    def run_platform(self):
        call(self.vm, 0x421d0, limit=1000000)
        call(self.vm, 0x1f074)

    def activate_guest(self):
        Stage2.activate_guest(self)

    def enable(self):
        vm = self.vm
        self.prepare_platform()
        hz = vm.cpr_read(3, 3, 14, 0, 0)
        interval = call(vm, 0x44f38, hz, call(vm, 0x44f10))
        require(interval == hz//5000, 'fréquence hv_start')
        vm.mem_write(TICK, struct.pack('<Q', interval))
        self.configure_irq()

    def configure_irq(self):
        vm = self.vm
        vm.mem_write(HOST+0x100000, struct.pack('<Q', AIC))
        vm.mem_write(AIC, struct.pack('<Q5I', MMIO, 3, 1024, 1, 1024, 1))
        vm.mem_write(AIC+56, struct.pack('<Q', 0x100))
        vm.mem_write(AIC+96, struct.pack('<QQ', 0x200, 0x400))
        vm.cpr_write(3, 4, 12, 0, 0, VECTOR)
        vm.cpr_write(*VPIDR, GUEST_MIDR)
        require(not self.leaf(0xf30000000), 'GICC accessible sans EL2')
        Stage2.enable(self)
        self.init_hooks = []
        self.listen(self.profile.alloc, self.service)
        self.listen(self.profile.debug, self.service)
        self.listen(self.profile.kick, self.service)
        self.steps = []
        self.gicc = []
        for off, op in {**READS, **WRITES}.items():
            if off < 0x19000:
                require(struct.unpack_from('<I', self.text, off)[0] == op, 'instruction Apple')
                self.listen(off, self.start_register, op)
        for off in self.trace_points:
            self.listen(off, self.trace)
        vm.reg_write(X0, BASE)
        vm.reg_write(X1, REGS)
        vm.reg_write(arm.UC_ARM64_REG_LR, STOP)
        vm.ctl_flush_tb()

    def start_register(self, vm, pc, size, word):
        # Registres Apple et minuteur pendant hv_start uniquement.
        require(vm.reg_read(PS) & 31 == 9 and self.steps == [START], 'registre hors hv_start')
        if word & (1 << 21):
            vm.reg_write(X0+(word & 31), 0)
        vm.reg_write(PC, pc+4)

    def trace(self, vm, pc, size, user):
        off = pc-HOST
        require(vm.reg_read(PS) & 31 == 9, 'vecteur hors EL2')
        if off == 0x1fe58:
            addr = vm.cpr_read(3, 4, 6, 0, 0)
            require(addr in (0xf30000000, 0xf30000004, 0xf30000008,
                             0xf3000000c, 0xf30000010), 'accès hors GICC')
            self.gicc.append(addr & 0xfff)
            return
        if off == 0x784c:
            lr = vm.cpr_read(3, 4, 12, 12, 0)
            if lr >> 62 == 1:
                priority = (lr >> 48) & 0xff
                pmr = (vm.cpr_read(3, 4, 12, 11, 7) >> 24) & 0xff
                vi = bool(vm.cpr_read(*HCR) & 128)
                require(lr & 0xffff == SPI and priority == 0x80, 'SPI ou priorité incorrects')
                require((pmr, vi) in ((0x80, False), (0xff, True)), 'masque de priorité')
                self.steps.append('VI' if vi else 'masqué')
            return
        require(off not in (0x3d0b8, 0x18dec, 0x1db00), 'sortie EL2 inattendue')
        if off == ENTER:
            require(vm.cpr_read(3, 4, 12, 11, 0) == 0x1405, 'ICH_HCR_EL2')
        if off == IAR:
            require(vm.cpr_read(*HCR) & 128, 'IAR sans VI')
        if off == EOI:
            require(vm.reg_read(X0) == SPI and not vm.cpr_read(*HCR) & 128 and
                    vm.cpr_read(3, 4, 12, 12, 0) >> 62 == 2, 'EOIR sans SPI actif')
        self.steps.append(off)

    def verify_guest(self):
        Stage2.verify_guest(self)
        self.check_text()
        self.check_alias(True)
        self.check_vgic()
        check_lock(self.vm, False, self.final_mask)
        require(not any(self.vm.cpr_read(3, 4, 12, 12, i) for i in range(8)), 'LR encore actif')


class Shell:
    hw_irq = HW
    watch_enable = True
    consumed = b''

    @property
    def sent(self):
        return self.acks

    def __init__(self, stage, mode):
        self.stage, self.vm = stage, stage.vm
        self.mode = mode
        self.deliver = mode != 'absent'
        self.tx = bytearray()
        self.enables = []
        self.masks = []
        self.acks = 0
        self.vm.hook_add(uni.UC_HOOK_MEM_WRITE, self.write, begin=UART+32, end=UART+32)
        enable = GIC36[0]+0x100+4*(SPI//32)
        if self.watch_enable:
            for reg in (enable, enable+0x80):
                self.vm.hook_add(uni.UC_HOOK_MEM_WRITE, self.enable, enable, begin=reg, end=reg)
        self.vm.hook_add(uni.UC_HOOK_MEM_READ, self.ack, begin=MMIO+0x100, end=MMIO+0x100)
        self.vm.hook_add(uni.UC_HOOK_MEM_WRITE, self.mask, begin=MMIO, end=MMIO+0xfff)

    def write(self, vm, access, addr, size, value, user):
        self.tx.append(value & 255)
        require(len(self.tx) < 1024*1024, 'trace UART excessive')
        if self.tx.endswith(PROMPT):
            vm.emu_stop()

    def enable(self, vm, access, addr, size, value, enable):
        if value & (1 << (SPI % 32)) and (addr == enable or self.enables):
            require(size == 4, 'largeur GICD')
            self.enables.append(addr == enable)
            if self.deliver and addr == enable:
                self.source(vm)

    def source(self, vm):
        vector = vm.reg_read(arm.UC_ARM64_REG_VBAR_EL1)+0x280
        vm.hook_add(uni.UC_HOOK_CODE, self.vector, begin=vector, end=vector)
        vm.mem_write(MMIO+0x100, struct.pack('<I', (1 << 16) | self.hw_irq))
        LINE(vm._uch, 1)

    def vector(self, vm, pc, size, user):
        require(vm.reg_read(PS) & 0x9f == 0x85 and vm.cpr_read(*HCR) & 128,
                'IRQ EL1h hors séquence')
        self.stage.steps.append('EL1')

    def ack(self, vm, access, addr, size, value, user):
        self.acks += 1
        LINE(vm._uch, 0)

    def mask(self, vm, access, addr, size, value, user):
        reg = addr - MMIO - 4*(self.hw_irq//32)
        require(reg in (0x200, 0x400) and size == 4 and value == 1 << (self.hw_irq % 32), 'masque AIC')
        self.masks.append(reg == 0x200)

    def expected_masks(self):
        return [True, False] if self.deliver else []

    def verify_probe(self):
        require(self.tx.endswith(PROMPT) and self.tx.count(READY) == 1, 'sonde ou shell absent')
        require(self.enables == [True, False], 'activation du SPI')
        require(self.acks == int(self.deliver), 'lecture AIC')
        require(self.masks == self.expected_masks(), f'séquence AIC {self.masks}')
        require(self.tx.count(OK) == int(self.deliver), 'résultat IRQ')
        require(self.tx.count(PASS) == 1 and b'[Bds]Booting Internal UEFI Shell' in self.tx,
                'démarrage Mu incomplet')
        result = self.tx.split(PASS, 1)[1]
        require(result.count(b'start failed: Time out') == int(not self.deliver) and
                result.count(b'start failed:') == int(not self.deliver), 'retour EFI')

    def run(self, entry):
        # Le shell exécute la sonde sans minuterie ConIn ni reprise par le banc.
        self.vm.emu_start(entry, 0, timeout=45000000)
        self.verify_probe()
        accesses = [8, 4, 0]
        if self.mode == 'delay':
            accesses += [4, 4, 4]  # lecture, fermeture puis restauration de PMR
        if self.deliver:
            accesses += [12, 16]
        require(self.stage.gicc == accesses, f'GICC {self.stage.gicc}')
        expected = [START, BIND, ENTER]
        if self.deliver:
            expected += [0x7480, IRQ]
            if self.mode == 'delay':
                expected.append('masqué')
            expected += ['VI', 'EL1', IAR, EOI]
        require(self.stage.steps == expected, f'trajet IRQ {self.stage.steps}')
        print('IRQ autonome', self.mode, 'OK')


if __name__ == '__main__':
    for mode in ('delay', 'normal', 'absent'):
        signal.alarm(60)
        option = '--irq-delay' if mode == 'delay' else '--irq'
        main(stage2=Native, probe_args=(option,), startup=COMMANDS,
             console_factory=lambda stage, ref, image: Shell(stage, mode))
        signal.alarm(0)
