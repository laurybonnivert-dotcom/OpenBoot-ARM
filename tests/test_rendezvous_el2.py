"""Tester directement les voies de rendez-vous du binaire t6040-halt corrigé."""
from dataclasses import replace
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
from mu_boot import arm, map_ram, platform_vm, uni
from mu_console import PC, PS
from mu_handoff import HOST, LAB, RESULT, STACK, STOP, call, load_host
from mu_sync import u64

# Offsets propres à l'image épinglée. Les autres profils gardent leurs tables.
IMAGE = replace(LAB, manifest='audit/t6040-rendezvous.sha256',
                begin=0x8fae0, end=0x95030, relocate=0x5a7c8)
SAVED = HOST+0x10df50
STARTED, WANT, MASK = HOST+0x10d4a0, HOST+0x10d53c, HOST+0x10d540
ACTIVE, OBSERVED, GATES = HOST+0x10d908, HOST+0x10df48, HOST+0xbbd160
SWITCH, WAIT, IPI = HOST+0x19114, HOST+0x18edc, HOST+0x5a548
LOG, PANIC, PARK = HOST+0x6025c, HOST+0x3cc48, HOST+0x18e5c
LR, X0 = arm.UC_ARM64_REG_LR, arm.UC_ARM64_REG_X0
SLOT = 13  # CPU invité 11


class RendezvousEL2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load_host(cls.ref, IMAGE)

    def setUp(self):
        vm = self.vm = platform_vm(bytes(4096), True, model=arm.UC_CPU_ARM64_MAX)
        map_ram(vm, HOST, 0x1000000)
        vm.mem_write(HOST, self.image)
        vm.reg_write(PS, 0x3c9)
        vm.cpr_write(3, 4, 1, 1, 0, 1 << 31)
        vm.cpr_write(3, 4, 13, 0, 2, 0)
        vm.reg_write(arm.UC_ARM64_REG_SP, HOST+STACK)
        call(vm, IMAGE.relocate, HOST, HOST+IMAGE.begin, HOST+IMAGE.end)
        self.assertEqual(u64(vm, HOST+0x7998), SAVED)
        self.assertEqual(vm.mem_read(PARK, 4), struct.pack('<I', 0xd503205f))
        vm.mem_protect(HOST, 0x78000, uni.UC_PROT_READ | uni.UC_PROT_EXEC)
        vm.mem_write(HOST+0xfcb74, struct.pack('<I', 0x6040))
        vm.mem_write(HOST+0xfcf40, bytes(4))
        vm.mem_write(WANT, struct.pack('<i', -1))
        vm.mem_write(STARTED, b'\1')
        vm.mem_write(STARTED+SLOT, b'\1')
        vm.mem_write(GATES+4*SLOT, struct.pack('<I', 11))
        vm.mem_write(MASK, struct.pack('<Q', 1 << SLOT))
        for pc in (IPI, LOG, PANIC, PARK):
            vm.hook_add(uni.UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(), begin=pc, end=pc)
        vm.ctl_flush_tb()

    def run_to(self, pc, expected, limit=12000000):
        self.vm.emu_start(pc, STOP, count=limit)
        self.assertEqual(hex(self.vm.reg_read(PC)), hex(expected))

    def resume(self, expected):
        self.run_to(self.vm.reg_read(LR), expected)

    def request(self):
        vm = self.vm
        vm.mem_write(RESULT, struct.pack('<4Q', 0xc200ff01, 0x10203, 0, 0))
        vm.reg_write(X0, RESULT)
        vm.reg_write(LR, STOP)
        self.run_to(HOST+0xd44, IPI)
        self.assertEqual(vm.reg_read(X0), SLOT)
        self.resume(STOP)
        self.assertEqual(u64(vm, RESULT), 0)
        self.assertEqual(vm.mem_read(GATES+4*SLOT, 4), struct.pack('<I', 13))

    def begin(self, switch=False):
        vm = self.vm
        vm.reg_write(LR, STOP)
        vm.reg_write(X0, SLOT)
        self.run_to(SWITCH if switch else WAIT, IPI)
        self.assertEqual(vm.reg_read(X0), SLOT)
        self.assertEqual(vm.mem_read(WANT, 4), struct.pack('<i', -1))
        self.assertEqual(vm.mem_read(ACTIVE, 1), b'\1')

    def fiq(self, late):
        vm = self.vm
        # Rejouer ADRP et LDR qui installent l’adresse du signal dans X23.
        for off in (0x234c8, 0x234d4):
            vm.emu_start(HOST+off, STOP, count=1)
        self.assertEqual(vm.reg_read(arm.UC_ARM64_REG_X23), ACTIVE)
        # Chemin rapide sélectionné. Ni FIQ physique ni IRQ virtuelle en attente.
        for reg, value in enumerate((1, 0, 0)):
            vm.reg_write(X0+reg, value)
        self.assertEqual(vm.mem_read(ACTIVE, 1), bytes(1))
        for off in (0x23590, 0x23628):
            vm.hook_add(uni.UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(),
                        begin=HOST+off, end=HOST+off)
        watch = vm.hook_add(uni.UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(),
                            begin=HOST+0x23588, end=HOST+0x23588)
        self.run_to(HOST+0x23580, HOST+0x23588, 100)
        vm.hook_del(watch)
        # Publication après le service local, juste avant le LDARB de contrôle.
        vm.mem_write(ACTIVE, bytes([late]))
        self.run_to(HOST+0x23588, HOST+(0x23590 if late else 0x23628), 100)

    def test_fiq_normal(self):
        self.fiq(False)

    def test_fiq_late(self):
        self.fiq(True)

    def test_return_on_retry(self):
        self.request()
        self.begin()
        self.resume(IPI)
        vm = self.vm
        self.assertEqual(vm.reg_read(X0), SLOT)
        self.assertEqual(u64(vm, MASK), 1 << SLOT)
        primary = vm.context_save()
        vm.cpr_write(3, 4, 13, 0, 2, SLOT)
        vm.reg_write(arm.UC_ARM64_REG_SP, HOST+0xd00000+SLOT*0x4000)
        self.run_to(HOST+0x784c, PARK, 50000)
        self.assertEqual(u64(vm, OBSERVED), 1 << SLOT)
        self.assertEqual(vm.mem_read(GATES+4*SLOT, 4), struct.pack('<I', 15))
        self.assertEqual(vm.mem_read(STARTED+SLOT, 1), bytes(1))
        vm.context_restore(primary)
        vm.ctl_flush_tb()
        self.resume(STOP)
        self.assertEqual(u64(vm, MASK), 0)
        self.assertEqual(vm.mem_read(ACTIVE, 1), bytes(1))

    def test_never_returns(self):
        self.request()
        self.begin()
        self.resume(IPI)
        self.assertEqual(self.vm.reg_read(X0), SLOT)
        self.resume(LOG)
        self.assertIn(b'Failed to rendezvous', bytes(self.vm.mem_read(self.vm.reg_read(X0), 64)))
        self.resume(PANIC)
        self.assertEqual(u64(self.vm, MASK), 1 << SLOT)
        self.assertEqual(u64(self.vm, OBSERVED), 0)
        self.assertEqual(self.vm.mem_read(ACTIVE, 1), b'\1')

    def test_switch_timeout(self):
        self.begin(True)
        self.resume(LOG)
        self.assertIn(b'switch cancelled', bytes(self.vm.mem_read(self.vm.reg_read(X0), 64)))
        self.resume(STOP)
        self.assertEqual(self.vm.reg_read(X0), 0)
        self.assertEqual(self.vm.mem_read(ACTIVE, 1), bytes(1))
        self.assertEqual(u64(self.vm, MASK), 1 << SLOT)
        self.assertEqual(self.vm.mem_read(WANT, 4), struct.pack('<i', -1))

    def test_switch_refuses_retiring(self):
        self.request()
        self.assertEqual(call(self.vm, SWITCH-HOST, SLOT), 0)
        self.assertEqual(self.vm.mem_read(WANT, 4), struct.pack('<i', -1))

    def test_switch_after_reply(self):
        self.begin(True)
        self.vm.mem_write(MASK, bytes(8))  # Sortie normale du secondaire simulée.
        self.resume(STOP)
        self.assertEqual(self.vm.reg_read(X0), 1)
        self.assertEqual(self.vm.mem_read(WANT, 4), struct.pack('<i', SLOT))
        self.assertEqual(self.vm.mem_read(ACTIVE, 1), bytes(1))


if __name__ == '__main__':
    RendezvousEL2.ref = Path(sys.argv.pop(1))
    unittest.main()
