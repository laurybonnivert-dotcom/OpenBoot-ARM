"""Comparer la lecture vidéo de PrePi avec et sans TLBI sur Unicorn 2.1.4."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
from mu_boot import ARGS, FB, arm, platform_vm
from mu_console import PC, PS
from mu_handoff import CALL, HOST, load_host, prepare, relocate
from mu_remap import NEW_ARGS, PAGE, READ_FB, TLBI, Remap, status

REF, FD = (Path(sys.argv.pop(1)) for _ in range(2))


class PrePi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load_host(REF)
        cls.fd = FD.read_bytes()

    def check_read(self, invalidate):
        vm = platform_vm(bytes(4096), True)
        relocate(vm, self.image)
        stage = Remap(vm)
        stage.build()
        prepare(vm, self.fd)
        stage.activate_guest()
        if not invalidate:
            # L’opcode initial est contrôlé par activate_guest. Seule la copie
            # RAM de ce témoin perd son TLBI. Les barrières restent en place.
            vm.mem_write(TLBI, struct.pack('<I', 0xd503201f))

        # Arrêt avant le stockage de la base vidéo et avant le contrôle du
        # démarrage complet. Les deux variantes suivent les mêmes adresses.
        vm.emu_start(HOST+CALL, READ_FB+4, count=2000000)
        self.assertEqual(vm.reg_read(PC), READ_FB+4)
        self.assertEqual(vm.reg_read(PS) & 0x1f, 5)
        self.assertEqual(stage.step, len(stage.path))
        self.assertEqual(status(vm), 2)
        self.assertIn((0, ARGS+16, 8), stage.reads)
        base = NEW_ARGS if invalidate else ARGS
        self.assertIn((2, base+16, 8), stage.reads)
        self.assertEqual(stage.reads[-1], (2, base+40, 8))
        self.assertEqual(vm.reg_read(arm.UC_ARM64_REG_X8), FB if invalidate else FB+PAGE)
        self.assertEqual(vm.mem_read(ARGS, PAGE), stage.old)
        self.assertEqual(vm.mem_read(NEW_ARGS, PAGE), stage.new)

    def test_normal(self):
        self.check_read(True)

    def test_without_tlbi(self):
        self.check_read(False)


if __name__ == '__main__':
    unittest.main()
