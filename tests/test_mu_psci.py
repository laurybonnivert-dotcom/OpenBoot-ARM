"""PSCI compilé du profil J614s. Un CPU émulé, changements de contexte séquentiels."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
from mu_layout import site, sites
from mu_boot import BASE, arm, platform_vm, uni
from mu_console import PC, PS
from mu_handoff import ENTER, ERET, HOST, RESULT, SAVED_SP, call, load_host, relocate
from mu_init import MALLOC, PSCI, Init
from mu_start import HOST_TREE, MPIDR, NCPU, SECONDARY, STARTED, X0
from mu_sync import IN_GUEST, u64

SMC, START_SECONDARY, INIT_SECONDARY, ENTER_SECONDARY = sites(0x40088, 0x189e4, 0x18afc, 0x18c58)
FLUSH, MMU, CALL4, WAIT = sites(0x46c6c, 0x4ff5c, 0x5a390, 0x5a44c)
VERSION, FEATURES = 0x84000000, 0x8400000a
ON32, ON64, INFO32, INFO64 = 0x84000003, 0xc4000003, 0x84000004, 0xc4000004
SLOTS = (0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13)
TPIDR = (3, 4, 13, 0, 2)


class Machine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load_host(cls.ref, Init.profile)

    def setUp(self):
        self.vm = platform_vm(bytes(4096), True, model=Init.cpu_model)
        relocate(self.vm, self.image, Init.profile)


class Topology(Machine):
    def rejected(self, fault, corrupt=None):
        visited = []

        class Broken(Init):
            def platform(self, vm, pc, size, data):
                visited.append(pc-HOST)
                super().platform(vm, pc, size, data)
                if pc == HOST+fault:
                    if fault == MALLOC:
                        vm.reg_write(X0, 0)
                    else:
                        corrupt(vm)

        with self.assertRaisesRegex(ValueError, 'hv_init refusé'):
            Broken(self.vm)
        self.assertEqual(visited[-1], fault)
        self.assertEqual(self.vm.mem_read(NCPU, 2), bytes(2))
        self.assertEqual(u64(self.vm, IN_GUEST), 0)

    def replace_prop(self, key, old, new):
        prefix = struct.pack('<32sI', key, 4)
        src = prefix+struct.pack('<I', old)
        pos = bytes(self.vm.mem_read(HOST_TREE, 0x4000)).index(src)
        self.vm.mem_write(HOST_TREE+pos+len(prefix), struct.pack('<I', new))

    def test_missing_slot(self):
        self.rejected(PSCI, lambda vm: self.replace_prop(b'cpu-id', 10, 8))

    def test_duplicate_logical_id(self):
        self.rejected(PSCI, lambda vm: self.replace_prop(b'logical-cpu-id', 11, 0))

    def test_out_of_range_slot(self):
        self.rejected(PSCI, lambda vm: self.replace_prop(b'cpu-id', 13, 0xffffffff))

    def test_bad_reg(self):
        self.rejected(PSCI, lambda vm: self.replace_prop(b'reg', 0x203, 0x202))

    def test_wrong_affinity(self):
        self.rejected(PSCI, lambda vm: vm.mem_write(MPIDR+64*10, struct.pack('<Q', 0x200)))

    def test_no_locks(self):
        self.rejected(MALLOC)


class Requests(Machine):
    def setUp(self):
        super().setUp()
        self.stage = Init(self.vm)
        # Reproduire le masque du seul CPU de démarrage après hv_start.
        self.vm.mem_write(STARTED, bytes([1])+bytes(23))
        self.vm.mem_write(IN_GUEST, struct.pack('<Q', 1))
        self.events = []
        for off in (FLUSH, MMU, CALL4, WAIT, START_SECONDARY, ENTER_SECONDARY, ENTER, ERET):
            self.vm.hook_add(uni.UC_HOOK_CODE, self.observe, begin=HOST+off, end=HOST+off)

    def observe(self, vm, pc, size, data):
        off = pc-HOST
        if off != FLUSH:
            args = tuple(vm.reg_read(X0+i) for i in range(3 if off == CALL4 else 1))
            self.events.append((off, *args))
        if off in (FLUSH, MMU, CALL4, WAIT):
            vm.reg_write(X0, 0)
            vm.reg_write(PC, vm.reg_read(arm.UC_ARM64_REG_LR))

    def request(self, function, target=0, arg=0, context=0):
        regs = struct.pack('<4Q', function, target, arg, context)
        self.vm.mem_write(RESULT, regs)
        self.assertEqual(call(self.vm, SMC, RESULT), 1)
        self.assertEqual(self.vm.mem_read(RESULT+8, 24), regs[8:])
        return struct.unpack('<q', self.vm.mem_read(RESULT, 8))[0]

    def test_features(self):
        self.assertEqual(self.request(VERSION), 0x10001)
        for fid in (VERSION, FEATURES, INFO32, INFO64, ON32, ON64):
            self.assertEqual(self.request(FEATURES, fid), 0)
        for fid in (0x84000002, 0x84000009, 0xc4000023):
            self.assertEqual(self.request(FEATURES, fid), -1)
            self.assertEqual(self.request(fid), -1)
        self.assertFalse(self.events)

    def test_all_affinities(self):
        for i, affinity in enumerate(self.stage.affinities):
            for fid in (INFO32, INFO64):
                for flag in (0, 1 << 31):
                    self.assertEqual(self.request(fid, flag | affinity), int(i != 0))
        self.assertEqual(self.request(INFO64, 0, 1), -2)
        self.assertEqual(self.request(ON64, 0, BASE), -4)
        self.assertFalse(self.events)

    def test_unknown_affinity(self):
        for affinity in (4, 0x100, 0x200, 0x10204, 0x10000, 1 << 32, 1 << 63):
            self.assertEqual(self.request(ON64, affinity, BASE), -2)
            self.assertEqual(self.request(INFO64, affinity), -2)
        self.assertFalse(self.events)
        self.stage.check_psci()

    def test_offline_host(self):
        self.assertEqual(self.request(ON64, 0x10203, BASE), -3)
        self.assertEqual(self.request(INFO64, 0x10203), 1)
        self.assertFalse(self.events)

    def test_bad_entry(self):
        for entry in (0, BASE+1):
            self.assertEqual(self.request(ON64, 1, entry), -9)
        self.assertFalse(self.events)

    def test_smc32(self):
        self.vm.mem_write(MPIDR+64*10+8, struct.pack('<Q', 1))
        self.assertEqual(self.request(ON32, (1 << 32) | 0x10200, BASE, 0x123456789), 0)
        slot = HOST+site(0x109548)+40*10
        self.assertEqual(struct.unpack('<5Q', self.vm.mem_read(slot, 40)),
                         (BASE & 0xffffffff, 0x23456789, 0, 0, 0))
        self.assertEqual(self.request(INFO32, 0x10200), 2)

    def test_unrequested_secondary(self):
        vm = self.vm
        quarantine = HOST+0x1b688
        vm.hook_add(uni.UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(), begin=quarantine, end=quarantine)
        vm.cpr_write(*TPIDR, 10)
        vm.reg_write(X0, HOST+site(0x109548)+40*10)
        vm.emu_start(HOST+ENTER_SECONDARY, 0, count=100000)
        self.assertEqual(vm.reg_read(PC), quarantine)
        self.assertEqual([event[0] for event in self.events], [ENTER_SECONDARY])
        self.stage.check_psci()

    def test_secondary_handoffs(self):
        vm = self.vm
        self.stage.build()
        # Microprogramme invité ADD X5, X0, #1 puis arrêt avant le NOP.
        vm.mem_write(BASE, struct.pack('<II', 0x91000405, 0xd503201f))
        vm.hook_add(uni.UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(), begin=BASE+4, end=BASE+4)
        mask = 1
        for cpu, slot in enumerate(SLOTS[1:], 1):
            self.events.clear()
            target = self.stage.affinities[cpu]
            context = (1 << 40) | slot
            vm.mem_write(MPIDR+64*slot+8, struct.pack('<Q', 1))
            self.assertEqual(self.request(ON64, target, BASE, context), 0)
            self.assertEqual(self.request(INFO64, target), 2)
            self.assertEqual(self.request(ON64, target, BASE), -5)
            launch = HOST+site(0x109548)+40*slot
            self.assertEqual(self.events, [(START_SECONDARY, slot), (MMU, slot),
                (CALL4, slot, HOST+INIT_SECONDARY, SECONDARY), (WAIT, slot),
                (CALL4, slot, HOST+ENTER_SECONDARY, launch)])
            mask |= 1 << slot
            self.assertEqual(u64(vm, IN_GUEST), mask)
            self.assertEqual(struct.unpack('<5Q', vm.mem_read(launch, 40)), (BASE, context, 0, 0, 0))
            primary = vm.context_save()
            vm.cpr_write(*TPIDR, slot)
            # Réserve indépendante de la pile du CPU 0 et des données de m1n1.
            stack = HOST+0xd00000+slot*0x4000
            vm.reg_write(arm.UC_ARM64_REG_SP, stack)
            vm.reg_write(X0, launch)
            vm.emu_start(HOST+ENTER_SECONDARY, 0, count=100000)
            self.assertEqual(vm.reg_read(PC), BASE+4)
            self.assertEqual(vm.reg_read(PS) & 31, 5)
            self.assertEqual([vm.reg_read(X0+i) for i in range(6)], [context, 0, 0, 0, BASE, context+1])
            self.assertEqual(self.events[-3:], [(ENTER_SECONDARY, launch), (ENTER, context), (ERET, context)])
            self.assertEqual(u64(vm, HOST+SAVED_SP+slot*8), stack-0x40-0x70)
            vm.context_restore(primary)
            self.assertEqual(vm.cpr_read(*TPIDR), 0)
            self.assertEqual(self.request(INFO64, target), 0)
            self.assertEqual(self.request(ON64, target, BASE), -4)
        self.assertEqual(vm.mem_read(STARTED, 24), bytes(int(i in SLOTS) for i in range(24)))
        self.stage.check_text()


if __name__ == '__main__':
    Machine.ref = Path(sys.argv.pop(1))
    unittest.main()
