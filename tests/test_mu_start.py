"""Entrée hv_start, préparation du vGIC et séparation des ADT en émulation."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
from mu_boot import ADT, BASE, arm, platform_vm, uni
from mu_console import PC, PS
from mu_handoff import CALL, ENTER, HOST, REGS, STOP, call, check_entry, load_host, prepare, relocate
from mu_stage2 import BLOCK, HCR, MAP, PAGE
from mu_start import (ALIAS, BLOCKS, BOOT_CPU, CHIP, HOST_TREE, START, TREE_PTR, TREE_SIZE,
                      X0, Start)
from mu_sync import IN_GUEST, u64
from mu_stop import ACTIVE, OBSERVED

REF, FD = (Path(sys.argv.pop(1)) for _ in range(2))


class Publication(unittest.TestCase):
    def test_block_mapping(self):
        # Appel isolé du même contrôle avec un bloc L2 complet.
        vm = platform_vm(bytes(4096), True, model=Start.cpu_model)
        relocate(vm, load_host(REF, Start.profile), Start.profile)
        stage = Start(vm)
        call(vm, 0x769c0, ALIAS, HOST_TREE, BLOCK, limit=500000)
        for offset in (0, BLOCK-PAGE):
            self.assertEqual(stage.leaf(ALIAS+offset), (HOST_TREE | 0x7fd, 25))
        self.assertIsNone(stage.leaf(ALIAS+BLOCK))
        stage.check_text()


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
        prepare(vm, self.fd, full_start=True, profile=Start.profile)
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

    def quarantine(self, events, first=0, second=0):
        self.until(HOST+0x1b680)  # WFE de hv_quarantine_park
        self.assertEqual(self.stage.events, events)
        self.assertEqual(self.vm.reg_read(PS) & 0x3df, 0x3c9)
        self.assertEqual(u64(self.vm, IN_GUEST), 0)
        self.assertEqual(self.vm.mem_read(ACTIVE, 4), struct.pack('<I', 1))
        self.assertEqual(u64(self.vm, OBSERVED), 1)
        self.assertEqual(self.vm.mem_read(HOST+0x1094a0, 24), bytes(24))
        self.assertEqual(self.vm.cpr_read(3, 3, 14, 2, 1) & 1, 0)
        self.assertEqual(self.stage.descriptor(ALIAS), first)
        self.assertEqual(self.stage.descriptor(ALIAS+PAGE), second)

    def test_error_after_complete_map(self):
        def error(cpu, pc, size, data):
            self.assertEqual(cpu.reg_read(X0), 0)
            cpu.reg_write(X0, 0xffffffff)

        # Refus même si les deux descripteurs sont valides.
        ret = HOST+0x76a1c
        self.vm.hook_add(uni.UC_HOOK_CODE, error, begin=ret, end=ret)
        self.quarantine([START, MAP], HOST_TREE | 0x7ff, (HOST_TREE+PAGE) | 0x7ff)

    def test_adt_overflow(self):
        self.vm.mem_write(TREE_PTR, struct.pack('<Q', (1 << 44)-PAGE))
        self.quarantine([START])

    def test_partial_success(self):
        def shorten(cpu, pc, size, data):
            cpu.reg_write(arm.UC_ARM64_REG_X2, PAGE)

        self.vm.hook_add(uni.UC_HOOK_CODE, shorten, begin=HOST+MAP, end=HOST+MAP)
        self.quarantine([START, MAP], HOST_TREE | 0x7ff)

    def test_map_failure_detected(self):
        def unaligned(cpu, pc, size, data):
            # Faire échouer le contrôle d’alignement dans le vrai hv_map_hw.
            cpu.reg_write(arm.UC_ARM64_REG_X2, 1)

        self.vm.hook_add(uni.UC_HOOK_CODE, unaligned, begin=HOST+MAP, end=HOST+MAP)
        self.quarantine([START, MAP])

    def test_false_success(self):
        def skip(cpu, pc, size, data):
            cpu.reg_write(X0, 0)
            cpu.reg_write(PC, cpu.reg_read(arm.UC_ARM64_REG_LR))

        self.vm.hook_add(uni.UC_HOOK_CODE, skip, begin=HOST+MAP, end=HOST+MAP)
        self.quarantine([START, MAP])

    def test_empty_adt(self):
        self.vm.mem_write(TREE_SIZE, bytes(4))
        self.quarantine([START])

    def test_sparse_slots(self):
        from mu_start import MPIDR
        self.assertEqual([u64(self.vm, MPIDR+64*i) for i in range(8, 14)],
                         [0, 0, 0x10200, 0x10201, 0x10202, 0x10203])
        self.stage.check_vgic()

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
