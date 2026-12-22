"""Refus de hv_init et conservation de son état jusqu’au premier ERET."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
from mu_boot import BASE, arm, platform_vm, uni
from mu_console import PC
from mu_handoff import HOST, check_entry, load_host, prepare, relocate
from mu_init import CNTHCTL, HV_INIT, ORDER, ROUTES, SMP, Init
from mu_stage2 import HCR
from mu_start import NCPU, START, TICK, X0
from mu_stop import ACTIVE
from mu_sync import IN_GUEST, u64

REF, FD = (Path(sys.argv.pop(1)) for _ in range(2))


class Initialization(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load_host(REF, Init.profile)
        cls.fd = FD.read_bytes()

    def setUp(self):
        self.vm = platform_vm(bytes(4096), True, model=Init.cpu_model)
        relocate(self.vm, self.image, Init.profile)

    def rejected(self, fault, expected):
        path = []

        class Refusal(Init):
            def platform(self, vm, pc, size, data):
                super().platform(vm, pc, size, data)
                path.append(pc-HOST)
                if pc-HOST == fault:
                    vm.reg_write(X0, 0)
                    vm.reg_write(PC, vm.reg_read(arm.UC_ARM64_REG_LR))

        with self.assertRaisesRegex(ValueError, 'hv_init refusé'):
            Refusal(self.vm)
        self.assertEqual(tuple(path), expected)
        self.assertEqual(u64(self.vm, IN_GUEST), 0)

    def test_quarantined(self):
        self.vm.mem_write(ACTIVE, struct.pack('<I', 1))
        self.rejected(None, (HV_INIT,))
        self.assertEqual(self.vm.cpr_read(*HCR), 1 << 31)

    def test_route_failure(self):
        self.rejected(ROUTES, ORDER[:ORDER.index(ROUTES)+1])
        self.assertEqual(self.vm.mem_read(NCPU, 2), bytes(2))
        self.assertEqual(self.vm.cpr_read(*HCR), 1 << 31)

    def test_secondary_failure(self):
        # Le résultat SMP n’est renvoyé qu’après le TLBI final.
        self.rejected(SMP, ORDER)
        self.assertEqual(self.vm.mem_read(NCPU, 2), struct.pack('<H', 12))

    def test_changed_tick(self):
        stage = Init(self.vm)
        self.vm.mem_write(TICK, bytes(8))
        with self.assertRaisesRegex(ValueError, 'minuteurs'):
            stage.setup_hv()

    def test_changed_hcr(self):
        stage = Init(self.vm)
        self.vm.cpr_write(*HCR, Init.guest_hcr & ~(1 << 18))
        with self.assertRaisesRegex(ValueError, 'HCR_EL2'):
            stage.setup_hv()

    def test_entry(self):
        vm = self.vm
        stage = Init(vm)
        self.assertEqual(tuple(stage.visits), ORDER)
        self.assertEqual(vm.cpr_read(*CNTHCTL), 0xc00)
        self.assertEqual(len(stage.snapshot()), 3)
        stage.build()
        prepare(vm, self.fd, full_start=True, profile=stage.profile)
        stage.activate_guest()
        vm.hook_add(uni.UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(), begin=BASE, end=BASE)
        vm.emu_start(HOST+START, 0, count=200000)
        self.assertEqual(vm.reg_read(PC), BASE)
        check_entry(vm, stage.frame)
        self.assertEqual(vm.cpr_read(*HCR), Init.guest_hcr)
        self.assertEqual(vm.cpr_read(*CNTHCTL), 0xc03)
        self.assertEqual(u64(vm, IN_GUEST), 1)
        stage.check_text()


if __name__ == '__main__':
    unittest.main()
