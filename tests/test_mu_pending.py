"""Échéances après réception de la dernière commande, sur le profil compilé."""
from pathlib import Path
import struct
import sys
import unittest

import test_mu_psci as p
import smp_recovery as r
from test_mu_parallel import Clock, Pending, ENTRY_WAIT, EXPIRED, PARK, hook
from mu_boot import BASE, arm, platform_vm, uni
from mu_console import PC
from mu_handoff import ENTER, HOST, RESULT, STOP, call, load_host, relocate
from mu_init import CORE_DATA
from mu_start import MPIDR, STARTED, X0
from mu_sync import IN_GUEST, u64

SMC_ENTRY, TICK, PET = 0x9c0, 0x194a0, 0x3cefc
AFTER_TICK = HOST+0x194bc


class DeadlineFixture(unittest.TestCase):
    firmware = Pending
    clock_type = Clock
    stops = (AFTER_TICK, PARK, HOST+ENTER)

    @classmethod
    def setUpClass(cls):
        cls.image = load_host(cls.ref, cls.firmware.profile)

    def setUp(self):
        vm = self.vm = platform_vm(bytes(4096), True, model=self.firmware.cpu_model)
        relocate(vm, self.image, self.firmware.profile)
        self.stage = self.firmware(vm)
        self.clock = self.clock_type(vm)
        self.pets = 0
        vm.mem_write(STARTED, bytes([1])+bytes(23))
        vm.mem_write(IN_GUEST, struct.pack('<Q', 1))
        for slot in p.SLOTS[1:]:
            vm.mem_write(MPIDR+64*slot+8, struct.pack('<Q', 1))
        hook(vm, self.observe, HOST+r.SIGNAL, HOST+PET, *self.stops)
        vm.ctl_flush_tb()

    def observe(self, vm, pc, size, data):
        if pc == HOST+r.SIGNAL:
            r.signal(vm, vm.reg_read(X0), 0)
        elif pc == HOST+PET:
            self.pets += 1
            vm.reg_write(PC, vm.reg_read(arm.UC_ARM64_REG_LR))
        else:
            vm.emu_stop()

    def request(self, fid, cpu, entry=0, context=0):
        self.vm.mem_write(RESULT, struct.pack('<4Q', fid, self.stage.affinities[cpu], entry, context))
        self.assertEqual(call(self.vm, SMC_ENTRY, RESULT, limit=200000), 1)
        return struct.unpack('<q', self.vm.mem_read(RESULT, 8))[0]

    def start_cpu(self, cpu):
        self.assertEqual(self.request(p.ON64, cpu, BASE, cpu), 0)
        self.assertEqual(r.gate(self.vm, p.SLOTS[cpu]), ENTRY_WAIT)
        self.assertEqual(self.request(p.INFO64, cpu), 2)


class Deadline(DeadlineFixture):
    def enter(self, cpu, expected):
        slot = p.SLOTS[cpu]
        vm = self.vm
        primary = vm.context_save()
        vm.cpr_write(*p.TPIDR, slot)
        vm.reg_write(X0, r.LAUNCH+40*slot)
        vm.emu_start(HOST+p.ENTER_SECONDARY, STOP, count=50000)
        self.assertEqual(vm.reg_read(PC), expected)
        vm.context_restore(primary)
        vm.ctl_flush_tb()

    def test_deadline_and_duplicate(self):
        self.start_cpu(11)
        self.clock.now += self.clock.hz-1
        self.assertEqual(self.request(p.ON64, 11, BASE+8, 999), -5)
        self.assertEqual(self.request(p.INFO64, 11), 2)
        self.clock.now += 1
        self.assertEqual(self.request(p.INFO64, 11), 1)
        self.assertEqual(self.request(p.ON64, 11, BASE+8, 999), -3)
        self.assertEqual(u64(self.vm, r.LAUNCH+40*p.SLOTS[11]+8), 11)
        self.assertEqual(r.gate(self.vm, p.SLOTS[11]), EXPIRED)
        self.assertEqual(u64(self.vm, IN_GUEST), 1)

    def test_tick_without_query(self):
        self.start_cpu(7)
        self.clock.now += self.clock.hz-1
        self.start_cpu(8)
        self.clock.now += 1
        self.vm.emu_start(HOST+TICK, STOP, count=50000)
        self.assertEqual(self.vm.reg_read(PC), AFTER_TICK)
        self.assertEqual(self.pets, 1)
        for cpu, gate, state in ((7, EXPIRED, 1), (8, ENTRY_WAIT, 2)):
            self.assertEqual(r.gate(self.vm, p.SLOTS[cpu]), gate)
            self.assertEqual(self.vm.mem_read(CORE_DATA+32*cpu, 4), struct.pack('<I', state))

    def test_late_without_tick(self):
        self.start_cpu(8)
        self.clock.now += self.clock.hz
        self.enter(8, PARK)
        self.assertEqual(r.gate(self.vm, p.SLOTS[8]), EXPIRED)
        self.assertEqual(self.request(p.INFO64, 8), 1)
        self.assertEqual(u64(self.vm, IN_GUEST), 1)

    def test_admission_before_deadline(self):
        self.start_cpu(7)
        self.clock.now += self.clock.hz-1
        self.enter(7, HOST+ENTER)
        self.clock.now += 2
        self.assertEqual(self.request(p.INFO64, 7), 0)
        self.assertEqual(self.request(p.ON64, 7, BASE), -4)
        self.assertEqual(u64(self.vm, IN_GUEST), 1 | (1 << p.SLOTS[7]))

    def test_admission_before_arming(self):
        # Un secondaire rapide peut déjà avoir franchi la porte à la fin de ob_send.
        vm = self.vm
        arm_pc = HOST+0xa2c
        watch = vm.hook_add(uni.UC_HOOK_CODE, self.observe, begin=arm_pc, end=arm_pc)
        vm.mem_write(RESULT, struct.pack('<4Q', p.ON64, self.stage.affinities[7], BASE, 7))
        vm.reg_write(X0, RESULT)
        vm.reg_write(arm.UC_ARM64_REG_LR, STOP)
        vm.emu_start(HOST+SMC_ENTRY, STOP, count=200000)
        self.assertEqual(vm.reg_read(PC), arm_pc)
        vm.hook_del(watch)
        self.assertEqual(r.gate(vm, p.SLOTS[7]), 2)
        self.enter(7, HOST+ENTER)
        vm.emu_start(arm_pc, STOP, count=50000)
        self.assertEqual(vm.reg_read(PC), STOP)
        self.assertEqual(u64(vm, RESULT), 0)
        self.clock.now += self.clock.hz
        self.assertEqual(self.request(p.INFO64, 7), 0)
        self.assertEqual(r.gate(vm, p.SLOTS[7]), 3)

    def test_counter_wrap(self):
        self.clock.now = (1 << 64)-10
        self.start_cpu(10)
        self.clock.now = self.clock.hz-11
        self.assertEqual(self.request(p.INFO64, 10), 2)
        self.clock.now += 1
        self.assertEqual(self.request(p.INFO64, 10), 1)


if __name__ == '__main__':
    Deadline.ref = Path(sys.argv.pop(1))
    unittest.main()
