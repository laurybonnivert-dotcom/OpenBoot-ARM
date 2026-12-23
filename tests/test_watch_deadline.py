"""Contrôler la borne hôte sur un vrai moteur du profil minuteur."""
import struct
import unittest

from test_psci_timer import run_bounded, uni


class Deadline(unittest.TestCase):
    def test_timeout_and_reuse(self):
        vm = uni.Uc(uni.UC_ARCH_ARM64, uni.UC_MODE_ARM)
        vm.mem_map(0x1000, 4096)
        # B . puis BR X0 (X0 vaut zéro, adresse de fin du moteur).
        vm.mem_write(0x1000, struct.pack('<II', 0x14000000, 0xd61f0000))
        with self.assertRaisesRegex(TimeoutError, 'délai hôte'):
            run_bounded(vm, 0x1000, 0.1)
        run_bounded(vm, 0x1004, 2)


if __name__ == '__main__':
    unittest.main()
