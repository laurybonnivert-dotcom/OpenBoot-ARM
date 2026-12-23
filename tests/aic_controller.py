"""Contrôleur EL2 du profil relay. Le code ARM64 décide du SPI, du LR et de VI."""
from dataclasses import replace
from pathlib import Path
import struct
import sys

sys.path.insert(0, 'scripts')
from mu_layout import use_rendezvous
use_rendezvous(mixed=True)
from mu_boot import arm, platform_vm, require, uni
from mu_console import PC
from mu_handoff import HOST, LAB, call, load_host, relocate

PROFILE = replace(LAB, manifest='audit/t6040-relay.sha256',
                  begin=0x8fbd0, end=0x95138, relocate=0x5b64c)
BIND, IRQ, DRAIN, UPDATE = 0x43cb8, 0x2326c, 0x1f434, 0x41660
IAR1, EOIR1, SEND, GXF = 0x417c8, 0x41ac4, 0x5b3c8, 0x17b9c
AIC, MMIO, DIST = HOST+0xc00000, HOST+0xc10000, HOST+0xc20000
STARTED, GATES, GLOBAL = HOST+0x10d4a0, HOST+0xbbd160, HOST+0x10d458
HW, SPI = 601, 89
LR, X0 = arm.UC_ARM64_REG_LR, arm.UC_ARM64_REG_X0


class Controller:
    def __init__(self, ref):
        self.image = load_host(ref, PROFILE)
        vm = self.vm = platform_vm(bytes(4096), True, model=arm.UC_CPU_ARM64_MAX)
        relocate(vm, self.image, PROFILE)
        vm.mem_protect(HOST, 0x7c000, uni.UC_PROT_READ | uni.UC_PROT_EXEC)
        vm.mem_write(HOST+0xfcb74, struct.pack('<I', 0x6040))
        vm.mem_write(HOST+0xfcf40, bytes(4))
        vm.mem_write(STARTED, b'\1')
        vm.mem_write(HOST+0x100000, struct.pack('<Q', AIC))
        vm.mem_write(HOST+0xbae4d8, struct.pack('<Q', DIST))
        vm.mem_write(AIC, struct.pack('<Q5I', MMIO, 3, 1024, 1, 1024, 1))
        vm.mem_write(AIC+56, struct.pack('<Q', 0x100))
        vm.mem_write(AIC+96, struct.pack('<QQ', 0x200, 0x400))
        self.masks, self.ipis = [], []
        self.banks = {}
        self.pmr = 0xff
        self.hcr = {}
        self.select(0)
        vm.hook_add(uni.UC_HOOK_CODE, self.system, begin=HOST, end=HOST+0x7bfff)
        vm.hook_add(uni.UC_HOOK_MEM_WRITE, self.mask, begin=MMIO, end=MMIO+0xfff)

    def select(self, cpu):
        self.vm.cpr_write(3, 4, 13, 0, 2, cpu)
        self.cpu = cpu
        self.lrs = self.banks.setdefault(cpu, [0]*8)

    def mask(self, vm, access, addr, size, value, user):
        reg = addr - MMIO - 4*(HW//32)
        require(reg in (0x200, 0x400) and size == 4 and value == 1 << (HW % 32),
                'écriture AIC inattendue')
        self.masks.append(reg == 0x200)

    def system(self, vm, pc, size, user):
        # Seules les interfaces absentes du modèle de CPU sont remplacées.
        if pc == HOST+SEND or pc == HOST+GXF:
            if pc == HOST+SEND:
                self.ipis.append(vm.reg_read(X0))
            else:
                vm.reg_write(X0, 0)
            vm.reg_write(PC, vm.reg_read(LR))
            return
        word, = struct.unpack_from('<I', self.image, pc-HOST)
        op, rt = word & ~31, word & 31
        if op == 0xd53c1100:  # HCR_EL2, VI reste sur la ligne simulée
            value = self.hcr.get(self.cpu, 1 << 31)
        elif op == 0xd51c1100:
            require(rt < 29, 'registre HCR non modélisé')
            self.hcr[self.cpu] = vm.reg_read(X0+rt)
            value = None
        elif op == 0xd53ccba0:  # ICH_ELRSR_EL2
            value = sum(1 << i for i, lr in enumerate(self.lrs) if not lr >> 62)
        elif op == 0xd53ccbe0:  # ICH_VMCR_EL2
            value = self.pmr << 24
        elif 0xd53ccc00 <= op < 0xd53ccd00:
            value = self.lrs[(op >> 5) & 7]
        elif 0xd51ccc00 <= op < 0xd51ccd00:
            require(rt < 29 or rt == 31, 'registre MSR non modélisé')
            self.lrs[(op >> 5) & 7] = vm.reg_read(X0+rt) if rt != 31 else 0
            value = None
        else:
            return
        if value is not None and rt != 31:
            require(rt < 29, 'registre MRS non modélisé')
            vm.reg_write(X0+rt, value)
        vm.reg_write(PC, pc+4)

    @property
    def vi(self):
        return bool(self.hcr.get(self.cpu, 0) & 128)

    def bind(self, affinity=0, spi=SPI):
        return call(self.vm, BIND, HW, spi, affinity, 0x60) == 1

    def event(self, reason=(1 << 16) | HW):
        self.vm.mem_write(MMIO+0x100, struct.pack('<I', reason))
        call(self.vm, IRQ, HOST+0xc30000)

    def iar(self):
        return call(self.vm, IAR1)

    def eoi(self, value):
        call(self.vm, EOIR1, value)
