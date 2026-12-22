"""Entrée hv_start, préparation du vGIC et séparation des ADT en émulation."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
from mu_boot import ADT, BASE, arm, platform_vm, uni
from mu_console import PC, PS
from mu_handoff import CALL, ENTER, HOST, REGS, STOP, check_entry, load_host, prepare, relocate
from mu_stage2 import HCR, MAP, PAGE
from mu_start import (ALIAS, BLOCKS, BOOT_CPU, CHIP, HOST_TREE, START, TREE_SIZE,
                      X0, Start)
from mu_sync import IN_GUEST, u64

REF, FD = (Path(sys.argv.pop(1)) for _ in range(2))


class Startup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load_host(REF, Start.profile)
        cls.fd = FD.read_bytes()

    def setUp(self):
        vm = self.vm = platform_vm(bytes(4096), True, model=Start.cpu_model)
        relocate(vm, self.image, Start.profile)
        self.stage = Start(vm)
        self.stage.build()
        prepare(vm, self.fd, full_start=True)
        self.stage.activate_guest()

    def until(self, target):
        # Arrêt explicite avant l’instruction cible, y compris au changement d’EL.
        def stop(cpu, pc, size, data):
            cpu.emu_stop()

        vm = self.vm
        vm.hook_add(uni.UC_HOOK_CODE, stop, begin=target, end=target)
        vm.emu_start(HOST+START, 0, count=200000)
        self.assertEqual(vm.reg_read(PC), target)
        self.stage.check_text()

    def test_entry_from_abi(self):
        # hv_start doit obtenir l’entrée et la liste d’arguments depuis X0/X1.
        for reg in (arm.UC_ARM64_REG_X21, arm.UC_ARM64_REG_X22):
            self.vm.reg_write(reg, 0xdeadbeef)
        self.until(BASE)
        check_entry(self.vm, Start.frame)
        self.assertEqual(self.stage.events, [START, MAP, CALL, ENTER])
        self.assertEqual(u64(self.vm, IN_GUEST), 1)
        self.stage.check_alias(False)

    def test_mapping_journal(self):
        self.until(HOST+ENTER)
        self.assertEqual(self.stage.snapshot(), self.stage.maps)
        self.assertEqual(self.stage.maps[-1], (ALIAS, HOST_TREE | 0x7fc, 2*PAGE, 1, 1))
        self.assertEqual(self.stage.descriptor(ADT), 0)

    def test_el1_reads_both_pages(self):
        # Microprogramme en RAM à la place du FD pour ce seul essai.
        # ldr x6,[x1] / ldr x7,[x2] / ldr x8,[x3] / nop
        vm = self.vm
        vm.mem_write(BASE, struct.pack('<4I', 0xf9400026, 0xf9400047, 0xf9400068, 0xd503201f))
        offsets = (0, PAGE, 2*PAGE-8)
        vm.mem_write(REGS+8, struct.pack('<3Q', *(ALIAS+d for d in offsets)))
        self.until(BASE+12)
        self.assertEqual(vm.reg_read(PS) & 31, 5)
        for i, d in enumerate(offsets):
            self.assertEqual(vm.reg_read(X0+6+i), u64(vm, HOST_TREE+d))
        self.assertEqual(vm.reg_read(X0+7), 0x5a5a5a5a5a5a5a5a)
        self.stage.check_alias(False)

    def test_boot_cpu_missing(self):
        self.vm.mem_write(BOOT_CPU, bytes([255])*4)
        self.until(STOP)
        self.assertEqual(self.stage.events, [START])
        self.assertEqual(u64(self.vm, IN_GUEST), 0)

    def test_missing_wfi_policy(self):
        self.vm.cpr_write(*HCR, Start.guest_hcr & ~(1 << 13))
        self.until(HOST+0x18914)  # branche de refus, avant hv_panic
        self.assertEqual(self.stage.events, [START])
        self.assertFalse(self.stage.writes)

    def test_wrong_chip_address(self):
        self.vm.mem_write(CHIP, struct.pack('<I', 0x8103))
        with self.assertRaisesRegex(ValueError, 'paramètres de la fenêtre'):
            self.until(BASE)
        self.assertEqual(self.vm.reg_read(X0), 0xf30000000)

    def test_truncated_adt(self):
        self.vm.mem_write(TREE_SIZE, struct.pack('<I', PAGE))
        with self.assertRaisesRegex(ValueError, 'paramètres de la fenêtre'):
            self.until(BASE)

    def test_map_failure_detected(self):
        def reject(cpu, pc, size, data):
            cpu.reg_write(X0, 1)
            cpu.reg_write(PC, cpu.reg_read(arm.UC_ARM64_REG_LR))

        self.vm.hook_add(uni.UC_HOOK_CODE, reject, begin=HOST+MAP, end=HOST+MAP)
        with self.assertRaisesRegex(ValueError, 'échec hv_map_hw'):
            self.until(BASE)
        self.assertEqual(self.stage.events, [START, MAP, CALL])

    def test_duplicate_affinity(self):
        self.vm.mem_write(BLOCKS[1]+8*0x41d8+12, bytes(4))
        with self.assertRaisesRegex(ValueError, 'affinité'):
            self.stage.check_vgic()

    def test_unexpected_guest_mask(self):
        self.vm.mem_write(IN_GUEST, struct.pack('<Q', 1))
        with self.assertRaisesRegex(ValueError, 'masque invité prérempli'):
            self.until(BASE)

    def test_bad_arguments(self):
        self.vm.reg_write(X0, BASE+PAGE)
        with self.assertRaisesRegex(ValueError, 'arguments hv_start'):
            self.until(BASE)


if __name__ == '__main__':
    unittest.main()
