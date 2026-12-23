"""Profil isolé. Intercepter WFE, la panique et la sortie sans exécuter de redémarrage."""
from dataclasses import replace
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, 'scripts')
from mu_layout import mixed_site, use_rendezvous
MIXED = __name__ == '__main__' and '--mixed' in sys.argv
if MIXED:
    sys.argv.remove('--mixed')
    use_rendezvous(mixed=True)
from mu_boot import arm, map_ram, platform_vm, uni
from mu_console import PC, PS
from mu_handoff import HOST, LAB, RESULT, STACK, STOP, call, load_host
from mu_sync import LOCKED, UNLOCKED, u64

IMAGE = replace(LAB, manifest='audit/t6040-quarantine.sha256',
                begin=0x8fb00, end=0x95068, relocate=0x5a998)
BHL, TIME, WDT = HOST+0xfae40, HOST+0xfae50, HOST+0xbacc29
STARTED, PINNED, MASK = HOST+0x10d4a0, HOST+0x10d538, HOST+0x10d540
MISSING, ACTIVE, GLOBAL = HOST+0x10d908, HOST+0x10d910, HOST+0x10d458
OBSERVED, GATES = HOST+0x10df48, HOST+0xbbd160
PROXY, LOCK, WAIT, SWITCH = 0x1f698, 0x1f7ec, 0x18edc, 0x1938c
SEND, UART, TRANSLATE = 0x5a718, 0x5c3cc, 0x1d4d8
PARK, PANIC, EXIT, LOG = 0x18e5c, 0x3ce20, 0x7964, 0x6042c
LR, X0 = arm.UC_ARM64_REG_LR, arm.UC_ARM64_REG_X0
TARGET = 13
if MIXED:
    IMAGE = replace(LAB, manifest='audit/t6040-mixed.sha256',
                    begin=0x8fb48, end=0x950b0, relocate=0x5aa10)
    SEND, UART, LOG = 0x5a76c, 0x5c424, 0x60484
PROXY, LOCK, SWITCH, PANIC, TRANSLATE, SEND, UART, LOG = map(
    mixed_site, (PROXY, LOCK, SWITCH, PANIC, TRANSLATE, SEND, UART, LOG))


class Quarantine(unittest.TestCase):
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
        self.assertEqual(u64(vm, HOST+0x7998), HOST+0x10df50)
        self.assertEqual(vm.mem_read(HOST+PARK, 4), struct.pack('<I', 0xd503205f))
        vm.mem_protect(HOST, 0x7c000, uni.UC_PROT_READ | uni.UC_PROT_EXEC)
        vm.mem_write(HOST+0xfcb74, struct.pack('<I', 0x6040))
        vm.mem_write(HOST+0xfcf40, bytes(4))
        vm.mem_write(PINNED, struct.pack('<ii', -1, -1))
        vm.mem_write(STARTED, b'\1')
        self.add_cpu(TARGET, 11)
        self.events = []
        self.proxy_calls = []
        for off in (SEND, UART, TRANSLATE, PARK, PANIC, EXIT, LOG):
            vm.hook_add(uni.UC_HOOK_CODE, self.observe, begin=HOST+off, end=HOST+off)
        vm.ctl_flush_tb()
        # Demande SMC compilée, avant le rendez-vous et hors verrou.
        vm.mem_write(RESULT, struct.pack('<4Q', 0xc200ff01, 0x10203, 0, 0))
        call(vm, 0xd44, RESULT)
        self.assertEqual(u64(vm, RESULT), 0)
        self.assertEqual(self.events, [(TARGET, False, False)])
        self.events.clear()
        call(vm, LOCK)
        self.lock_state(LOCKED)
        vm.mem_write(WDT, b'\1')

    def add_cpu(self, slot, gate):
        vm = self.vm
        vm.mem_write(STARTED+slot, b'\1')
        vm.mem_write(GATES+4*slot, struct.pack('<I', gate))
        vm.mem_write(MASK, struct.pack('<Q', u64(vm, MASK) | (1 << slot)))

    def lock_state(self, expected):
        self.assertEqual(struct.unpack('<qi', self.vm.mem_read(BHL, 12)), expected)

    def observe(self, vm, pc, size, data):
        off = pc-HOST
        if off in (PARK, PANIC, EXIT):
            vm.emu_stop()
            return
        if off == SEND:
            isolated = bool(vm.mem_read(GLOBAL, 1)[0])
            self.events.append((vm.reg_read(X0), bool(vm.mem_read(ACTIVE, 1)[0]), isolated))
            if isolated:
                self.lock_state(UNLOCKED)
        if off in (TRANSLATE, UART):
            self.proxy_calls.append(off)
            vm.reg_write(X0, 3 if off == UART else 0)  # EXC_EXIT_GUEST
        vm.reg_write(PC, vm.reg_read(LR))

    def until(self, off, expected):
        vm = self.vm
        vm.reg_write(LR, STOP)
        vm.reg_write(X0, RESULT+0x1000)
        for i in range(1, 4):
            vm.reg_write(X0+i, 0)
        vm.emu_start(HOST+off, STOP, count=12000000)
        self.assertEqual(hex(vm.reg_read(PC)), hex(HOST+expected))

    def isolated(self, mask):
        vm = self.vm
        self.lock_state(UNLOCKED)
        self.assertEqual(u64(vm, MASK), mask)
        self.assertEqual(u64(vm, MISSING), mask)
        self.assertEqual(u64(vm, OBSERVED), 1)
        self.assertEqual(vm.mem_read(GLOBAL, 4), struct.pack('<I', 1))
        self.assertEqual(vm.mem_read(ACTIVE, 1), b'\1')
        self.assertEqual(vm.mem_read(WDT, 1), bytes(1))
        self.assertEqual(vm.reg_read(PS) & 0x3cf, 0x3c9)
        self.assertEqual(vm.mem_read(STARTED+TARGET, 1), b'\1')
        self.assertEqual(vm.mem_read(GATES+4*TARGET, 4), struct.pack('<I', 13))

    def test_before_proxy(self):
        self.assertEqual(self.vm.mem_read(TIME, 1), b'\1')
        self.until(PROXY, PARK)
        self.isolated(1 << TARGET)
        self.assertEqual(self.proxy_calls, [])
        self.assertEqual(self.events, [(TARGET, True, False)]*2+[(TARGET, True, True)])

    def test_exit_guest(self):
        self.vm.mem_write(TIME, bytes(1))
        self.until(PROXY, PARK)
        self.isolated(1 << TARGET)
        self.assertEqual(self.proxy_calls, [TRANSLATE]*3+[UART])

    def test_two_missing(self):
        self.add_cpu(10, 13)
        self.until(WAIT, PARK)
        self.isolated((1 << TARGET) | (1 << 10))

    def test_late_arrivals(self):
        vm = self.vm
        vm.mem_write(STARTED+1, b'\1')
        self.until(WAIT, PARK)
        self.isolated(1 << TARGET)
        # Un répondant qui reprend le verrou puis le CPU 11 à la sortie EL2.
        for slot, path in [(1, LOCK), (TARGET, 0x784c)]:
            vm.cpr_write(3, 4, 13, 0, 2, slot)
            vm.reg_write(arm.UC_ARM64_REG_SP, HOST+0xd00000+slot*0x4000)
            self.until(path, PARK)
            self.lock_state(UNLOCKED)
        self.assertEqual(u64(vm, OBSERVED), 3 | (1 << TARGET))
        self.assertEqual(u64(vm, MASK), 0)
        self.assertEqual(u64(vm, MISSING), 1 << TARGET)
        self.assertEqual(vm.mem_read(GATES+4*TARGET, 4), struct.pack('<I', 13))

    def test_mixed_missing(self):
        self.add_cpu(10, 11)
        if MIXED:
            self.until(WAIT, PARK)
            self.isolated((1 << TARGET) | (1 << 10))
            self.assertEqual(self.vm.mem_read(GATES+40, 4), struct.pack('<I', 11))
            self.assertEqual(self.events, [(s, True, False) for s in (10, TARGET, TARGET)] +
                             [(s, True, True) for s in (10, TARGET)])
            return
        self.until(WAIT, PANIC)
        self.lock_state(LOCKED)
        self.assertEqual(u64(self.vm, MISSING), 0)
        self.assertEqual(u64(self.vm, MASK), (1 << TARGET) | (1 << 10))

    if MIXED:
        def rejected(self):
            self.until(WAIT, PANIC)
            self.lock_state(LOCKED)
            self.assertEqual(u64(self.vm, MISSING), 0)
            self.assertEqual(u64(self.vm, OBSERVED), 0)
            self.assertEqual(self.vm.mem_read(GLOBAL, 4), bytes(4))

        def test_no_stop_request(self):
            self.add_cpu(TARGET, 11)
            self.rejected()

        def test_slot_hole(self):
            self.add_cpu(8, 11)
            self.rejected()

        def test_partial_launch(self):
            self.add_cpu(10, 16)
            self.rejected()

        def test_not_started(self):
            self.add_cpu(10, 11)
            self.vm.mem_write(STARTED+10, bytes(1))
            self.rejected()

        def test_untracked_bit(self):
            self.vm.mem_write(MASK, struct.pack('<Q', (1 << 63) | (1 << TARGET)))
            self.rejected()

    def test_nested_lock(self):
        call(self.vm, LOCK)
        self.until(WAIT, PANIC)
        self.lock_state((0, 2))
        self.assertEqual(u64(self.vm, OBSERVED), 0)

    def test_pinned(self):
        self.vm.mem_write(PINNED, struct.pack('<i', 0))
        self.until(WAIT, PANIC)
        self.lock_state(LOCKED)
        self.assertEqual(self.vm.mem_read(GLOBAL, 4), bytes(4))

    def test_late_entry(self):
        vm = self.vm
        self.until(WAIT, PARK)
        self.isolated(1 << TARGET)
        vm.cpr_write(3, 4, 13, 0, 2, TARGET)
        vm.reg_write(arm.UC_ARM64_REG_SP, HOST+0xd00000+TARGET*0x4000)
        self.until(0x1064, PARK)  # ob_halt_here, avant le traitement du SMC
        self.assertEqual(u64(vm, OBSERVED), 1 | (1 << TARGET))
        self.assertEqual(u64(vm, MASK), 0)
        self.assertEqual(vm.mem_read(STARTED+TARGET, 1), b'\1')
        self.assertEqual(vm.mem_read(GATES+4*TARGET, 4), struct.pack('<I', 13))

    def test_optional(self):
        self.vm.mem_write(STARTED+1, b'\1')
        self.vm.mem_write(GATES+4, struct.pack('<I', 11))
        self.assertEqual(call(self.vm, SWITCH, 1, limit=12000000), 0)
        self.lock_state(LOCKED)
        self.assertEqual(self.vm.mem_read(GLOBAL, 4), bytes(4))
        self.assertEqual(self.vm.mem_read(ACTIVE, 1), bytes(1))
        self.assertEqual(u64(self.vm, MASK), 1 << TARGET)


if __name__ == '__main__':
    Quarantine.ref = Path(sys.argv.pop(1))
    unittest.main()
