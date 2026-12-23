"""Exécuter les deux publications SMP, hv_init_secondary et l’entrée EL1h."""
from pathlib import Path
import struct
import subprocess
import sys
import unittest

import test_mu_psci as p
from mu_layout import init_callback, site, sites
from mu_boot import BASE, arm, require, uni
from mu_console import PC, PS
from mu_handoff import ENTER, ERET, HOST, RESULT, SAVED_SP, STOP, call, prepare
from mu_init import CNTHCTL, CORE_DATA, Init
from mu_retry import LLVM, VECTOR, bl
from mu_stage2 import HCR, VTCR, VTTBR
from mu_start import LR_COUNT, MPIDR, READS, SECONDARY, START, STARTED, TICK, WRITES, X0
from mu_stop import TEXT_SIZE
from mu_sync import IN_GUEST, READ_BIT, u64

LR, SP = arm.UC_ARM64_REG_LR, arm.UC_ARM64_REG_SP
# Positions dans le binaire épinglé par load_host. Les sauts omettent seulement
# la signalisation matérielle. Les deux côtés utilisent la même spin_table.
SEND, POLL = sites(0x5a3ec, 0x5a434)
RECEIVE, ACK, ACCEPT, INVOKE, CLEAR, DONE = sites(0x597b0, 0x597cc, 0x59800, 0x59820, 0x5982c, 0x59834)
WAIT_LOOP = p.WAIT+0x28
VBAR = (3, 0, 12, 0, 0)
# L'opérande Rt peut différer des lectures de hv_start.
APPLE = [(READS[site] ^ READ_BIT) & ~31 for site in
         (0x18624, 0x18668, 0x18670, 0x18678, 0x18684, 0x186ac, 0x186d0, 0x186d8)]
ROUTE, TVAL, CTL = (WRITES[site] & ~31 for site in (0x186e0, 0x18744, 0x18748))
VTR = READS[site(0x40acc)] & ~31
GIC = [WRITES[site] & ~31 for site in
       (site(0x40b50), site(0x40b54), site(0x40b58), *(site(0x40b1c)+4*i for i in range(8)))]


def gxf_entry(ref, image):
    # La table de symboles appartient à l'ELF brut, sans le biais de 0x4000.
    elf = ref/'m1n1_windows/build/m1n1-raw.elf'
    lines = subprocess.check_output([LLVM/'llvm-nm', '--defined-only', elf], text=True)
    symbols = {parts[2]: int(parts[0], 16) for parts in map(str.split, lines.splitlines())
               if len(parts) == 3 and parts[1] in ('t', 'T')}
    require(symbols['hv_init_secondary'] == p.INIT_SECONDARY and
            symbols['hv_enter_secondary'] == p.ENTER_SECONDARY, 'image secondaire incompatible')
    entry = symbols['gxf_init']
    # Le binaire chargé est épinglé par load_host. Refuser un ELF discordant.
    first = next(pc for pc in range(p.INIT_SECONDARY, p.ENTER_SECONDARY, 4)
                 if image[pc+3] & 0xfc == 0x94)
    require(image[first:first+4] == bl(entry, first), 'appel gxf_init inattendu')
    return HOST+entry


class SmpWatch:
    """Arrêter le banc si CPU_ON ne rend pas la main au client EFI."""

    def __init__(self, vm, limit=8192):
        self.limit = limit
        self.phase = None
        for off in (p.CALL4, p.WAIT, POLL-4, WAIT_LOOP):
            vm.hook_add(uni.UC_HOOK_CODE, self.observe, begin=HOST+off, end=HOST+off)

    def observe(self, vm, pc, size, data):
        if pc-HOST in (p.CALL4, p.WAIT):
            self.slot, self.spins = vm.reg_read(X0), 0
            if pc == HOST+p.WAIT:
                self.phase = 'fin de hv_init_secondary'
            else:
                target = vm.reg_read(X0+1)-HOST
                require(target in (p.INIT_SECONDARY, p.ENTER_SECONDARY), 'commande SMP inconnue')
                self.phase = 'réception de ' + ('hv_init_secondary' if target == p.INIT_SECONDARY
                                                 else 'hv_enter_secondary')
            return
        require(self.phase, 'attente SMP sans commande')
        self.spins += 1
        if self.spins >= self.limit:
            raise TimeoutError(f'SMP {self.slot} bloqué, {self.phase}')


class Secondary(p.Machine):
    # Le profil de récupération publie aussi la commande MMU.
    bounded = False
    native_gic = False

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.gxf = gxf_entry(cls.ref, cls.image)

    def setUp(self):
        super().setUp()
        vm = self.vm
        self.stage = Init(vm)
        self.stage.build()
        prepare(vm, self.fd, full_start=True, profile=self.stage.profile)
        self.stage.activate_guest()
        # Laisser hv_start construire hv_secondary_info et le masque du CPU 0.
        # Restaurer ensuite le contexte appelant en conservant la RAM publiée.
        caller = vm.context_save()
        self.until(HOST+START, HOST+ENTER)
        for hook in self.stage.init_hooks:
            vm.hook_del(hook)
        vm.context_restore(caller)
        self.assertEqual(u64(vm, IN_GUEST), 1)
        self.assertEqual(u64(vm, SECONDARY), self.stage.guest_hcr)
        self.assertEqual(u64(vm, SECONDARY+12*8), 0xc03)
        self.assertEqual(vm.mem_read(LR_COUNT, 24), bytes([8])+bytes(23))
        vm.mem_write(BASE, struct.pack('<II', 0x91000405, 0xd503201f))
        self.watch = SmpWatch(vm)
        self.messages = []
        self.entries = []
        for off in (p.FLUSH, p.MMU, SEND, ACK, p.ENTER_SECONDARY, ENTER, ERET):
            vm.hook_add(uni.UC_HOOK_CODE, self.transport, begin=HOST+off, end=HOST+off)
        vm.ctl_flush_tb()

    def until(self, begin, end):
        vm = self.vm
        hook = vm.hook_add(uni.UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(), begin=end, end=end)
        try:
            vm.emu_start(begin, 0, count=500000)
            self.assertEqual(vm.reg_read(PC), end)
        finally:
            vm.hook_del(hook)

    def transport(self, vm, pc, size, data):
        off = pc-HOST
        if off in (p.ENTER_SECONDARY, ENTER, ERET):
            self.entries.append(off)
            return
        if off == SEND:
            self.assertEqual(vm.reg_read(X0), self.slot)
            packet = struct.unpack('<5Q', vm.mem_read(self.mailbox+16, 40))
            self.messages.append((self.slot, *packet))
            vm.reg_write(PC, HOST+POLL)
            return
        if off == ACK:
            self.assertEqual(vm.reg_read(X0+19), self.mailbox)
            vm.reg_write(PC, HOST+ACCEPT)
            return
        if off == p.MMU:
            self.assertEqual(vm.reg_read(X0), self.slot)
        vm.reg_write(X0, 0)
        vm.reg_write(PC, vm.reg_read(LR))

    def blocked(self, loop, length, budget=120):
        # Un budget d'instructions borne le test, sans ajouter de timeout à m1n1.
        vm = self.vm
        vm.emu_start(vm.reg_read(PC), STOP, count=budget)
        self.assertIn(vm.reg_read(PC), range(HOST+loop, HOST+loop+length, 4))
        self.check_waiting()

    def publish_init(self, cpu):
        vm = self.vm
        self.cpu, self.slot = cpu, p.SLOTS[cpu]
        self.context = (1 << 40) | self.slot
        self.stack = HOST+0xd00000+self.slot*0x4000
        self.messages.clear()
        self.entries.clear()
        self.mask = u64(vm, IN_GUEST)
        self.mailbox = MPIDR+64*self.slot
        vm.mem_write(self.mailbox+8, struct.pack('<Q', 1))
        vm.mem_write(RESULT, struct.pack('<4Q', p.ON64, self.stage.affinities[cpu], BASE, self.context))
        vm.reg_write(X0, RESULT)
        vm.reg_write(LR, STOP)
        self.until(HOST+p.SMC, HOST+POLL)
        self.assertEqual(u64(vm, self.mailbox+8), 1)
        self.check_waiting()

    def pause_request(self, cpu, delay=False):
        self.publish_init(cpu)
        vm = self.vm
        if delay:
            self.blocked(POLL-4, 16, 12000)
        self.receive_init()
        self.until(vm.reg_read(PC), HOST+p.WAIT)
        self.assertEqual(vm.reg_read(X0), self.slot)
        self.blocked(WAIT_LOOP, 12, 12000 if delay else 120)

    def receive_init(self, fresh=None):
        vm = self.vm
        primary = vm.context_save()
        try:
            if fresh is not None:
                vm.context_restore(fresh)
                vm.ctl_flush_tb()
            # Reprendre la boucle SMP du secondaire après le réveil initial.
            vm.cpr_write(*p.TPIDR, self.slot)
            vm.reg_write(SP, self.stack)
            vm.reg_write(X0+19, self.mailbox)
            self.until(HOST+RECEIVE, HOST+p.INIT_SECONDARY)
            self.assertEqual(vm.reg_read(X0), SECONDARY)
            self.assertEqual(u64(vm, self.mailbox+8), 2 + self.bounded)
            self.pending = vm.context_save()
        finally:
            vm.context_restore(primary)
            vm.ctl_flush_tb()

    def check_waiting(self):
        self.assertEqual(self.messages, [(self.slot, HOST+init_callback(p.INIT_SECONDARY), SECONDARY, 0, 0, 0)])
        self.assertEqual(self.vm.mem_read(CORE_DATA+32*self.cpu, 4), struct.pack('<I', 2))
        self.assertEqual(self.vm.mem_read(STARTED+self.slot, 1), b'\0')
        self.assertEqual(u64(self.vm, IN_GUEST), self.mask)
        self.assertFalse(self.entries)

    def system(self, vm, pc, size, data):
        # Hook temporaire limité à l'appel secondaire dans le texte vérifié.
        if pc == self.gxf:
            self.gxf_calls += 1
            vm.reg_write(PC, vm.reg_read(LR))
            return
        op, = struct.unpack('<I', vm.mem_read(pc, 4))
        key, rt = op & ~31, op & 31
        if key not in (*APPLE, ROUTE, TVAL, CTL, VTR, *GIC):
            return
        self.assertEqual(vm.reg_read(PS) & 31, 9)
        reg = {29: arm.UC_ARM64_REG_FP, 30: LR}.get(rt, X0+rt)
        if key == VTR:
            self.assertNotEqual(rt, 31)
            if self.native_gic:
                self.assertEqual(vm.cpr_read(3, 4, 12, 11, 1), 7)
            else:
                vm.reg_write(reg, 7)
            self.trace.append((key, 7))
        else:
            value = 0 if rt == 31 else vm.reg_read(reg)
            if key in APPLE:
                # Ne conserver aucune valeur de registre Apple dans le journal.
                require(value == (self.stage.hacr if key == APPLE[0] else 0),
                        'état Apple secondaire inattendu')
                self.apple.append(key)
            else:
                self.trace.append((key, value))
        if not self.native_gic or key not in (VTR, *GIC):
            vm.reg_write(PC, pc+4)

    def initialize_secondary(self):
        vm = self.vm
        self.gxf_calls, self.trace, self.apple = 0, [], []
        primary = vm.context_save()
        hook = vm.hook_add(uni.UC_HOOK_CODE, self.system, begin=HOST, end=HOST+TEXT_SIZE-1)
        try:
            vm.context_restore(self.pending)
            # Une omission dans hv_init_secondary ne doit pas hériter du CPU 0.
            vm.cpr_write(*HCR, 1 << 31)
            for reg in (VTCR, VTTBR, VBAR, CNTHCTL):
                vm.cpr_write(*reg, 0)
            vm.ctl_flush_tb()
            self.until(vm.reg_read(PC), HOST+CLEAR)
            self.assertEqual(vm.reg_read(SP), self.stack)
            self.stage.check_registers(True)
            self.assertEqual(vm.cpr_read(*VBAR), VECTOR)
            self.assertEqual(vm.cpr_read(*CNTHCTL), 0xc03)
            self.assertEqual(self.gxf_calls, 1)
            self.assertEqual(self.apple, APPLE)
            self.assertEqual(vm.mem_read(LR_COUNT+self.slot, 1), b'\x08')
            interval = vm.cpr_read(3, 3, 14, 0, 0)//100
            expected = [(ROUTE, 3), (GIC[0], 0), (GIC[1], 0xff000000), (GIC[2], 0x1405),
                        (VTR, 7), *((op, 0) for op in GIC[3:]), (TVAL, interval), (CTL, 1)]
            require(self.trace == expected, 'routage ou cadence secondaire')
            self.check_waiting()
            self.assertEqual(u64(vm, self.mailbox+16), HOST+init_callback(p.INIT_SECONDARY))
            self.until(HOST+CLEAR, HOST+DONE)
            self.assertEqual(u64(vm, self.mailbox+16), 0)
            return vm.context_save()
        finally:
            vm.hook_del(hook)
            vm.context_restore(primary)
            vm.ctl_flush_tb()

    def receive_launch(self, secondary):
        vm = self.vm
        self.assertEqual(len(self.messages), 2)
        slot, entry, launch, *rest = self.messages[1]
        self.assertEqual((slot, entry, launch, rest),
                         (self.slot, HOST+p.ENTER_SECONDARY, HOST+site(0x109548)+40*self.slot, [0, 0, 0]))
        self.assertEqual(u64(vm, IN_GUEST), self.mask if self.bounded else self.mask | 1 << slot)
        self.assertEqual(vm.mem_read(STARTED+slot, 1), bytes([not self.bounded]))
        self.assertEqual(vm.mem_read(CORE_DATA+32*self.cpu, 4), struct.pack('<I', 2))
        primary = vm.context_save()
        try:
            vm.context_restore(secondary)
            vm.ctl_flush_tb()
            self.assertEqual(vm.cpr_read(*p.TPIDR), slot)
            self.stage.check_registers(True)
            self.until(vm.reg_read(PC), HOST+INVOKE)
            self.assertEqual(vm.reg_read(X0+23), entry)
            self.assertEqual(vm.reg_read(X0), launch)
            self.assertEqual(u64(vm, self.mailbox+8), 3 + self.bounded)
            # La valeur attendue de X5 doit provenir de l'addition en EL1.
            vm.reg_write(X0+5, 0)
            return vm.context_save()
        finally:
            vm.context_restore(primary)
            vm.ctl_flush_tb()

    def finish_request(self, secondary):
        vm = self.vm
        self.check_waiting()
        self.assertEqual(vm.cpr_read(*p.TPIDR), 0)
        self.until(vm.reg_read(PC), HOST+POLL)
        accepted = self.receive_launch(secondary)
        slot = self.slot
        primary = vm.context_save()
        try:
            vm.emu_start(vm.reg_read(PC), STOP, count=100000)
            self.assertEqual(vm.reg_read(PC), STOP)
            self.assertEqual(vm.reg_read(X0), 1)
            self.assertEqual(u64(vm, RESULT), 0)
            self.assertEqual(vm.mem_read(CORE_DATA+32*self.cpu, 4), struct.pack('<I', 2))
            primary = vm.context_save()
            vm.context_restore(accepted)
            vm.ctl_flush_tb()
            self.until(HOST+INVOKE, BASE+4)
            self.assertEqual(self.entries, [p.ENTER_SECONDARY, ENTER, ERET])
            self.assertEqual(vm.reg_read(PS) & 31, 5)
            self.assertEqual(vm.reg_read(X0), self.context)
            self.assertEqual(vm.reg_read(X0+5), self.context+1)
            self.assertEqual(u64(vm, HOST+SAVED_SP+slot*8), self.stack-0xb0)
        finally:
            vm.context_restore(primary)
            vm.ctl_flush_tb()
        vm.mem_write(RESULT, struct.pack('<4Q', p.INFO64, self.stage.affinities[self.cpu], 0, 0))
        self.assertEqual(call(vm, p.SMC, RESULT), 1)
        self.assertEqual(u64(vm, RESULT), 0)
        self.stage.check_text()

    def test_other_smc_ignored(self):
        # SMC #1 doit suivre le traitement normal des traps par Unicorn.
        vm = self.vm
        exceptions = []

        def stop(cpu, number, data):
            exceptions.append((number, cpu.reg_read(PC)))
            cpu.emu_stop()

        vm.hook_add(uni.UC_HOOK_INTR, stop)
        vm.mem_write(BASE, struct.pack('<I', 0xd4000023))
        vm.reg_write(X0, p.VERSION)
        vm.reg_write(X0+4, BASE)
        vm.ctl_flush_tb()
        vm.emu_start(HOST+ENTER, STOP, count=10000)
        self.assertEqual(exceptions, [(12, BASE)])  # EXCP_HYP_TRAP
        self.assertEqual(vm.reg_read(PS) & 31, 5)
        self.assertEqual(vm.reg_read(X0), p.VERSION)
        self.assertFalse(self.messages)

    def test_all_secondaries(self):
        for cpu in range(1, 12):
            with self.subTest(cpu=cpu):
                self.pause_request(cpu)
                self.finish_request(self.initialize_secondary())
        expected = bytes(8 if i in p.SLOTS else 0 for i in range(24))
        self.assertEqual(self.vm.mem_read(LR_COUNT, 24), expected)

    def test_delayed_ack_and_completion(self):
        self.pause_request(8, delay=True)
        self.finish_request(self.initialize_secondary())

    def test_missing_completion(self):
        # Une fin de commande sur un autre emplacement ne libère pas le primaire.
        other = MPIDR+64*p.SLOTS[10]
        self.vm.mem_write(other+8, struct.pack('<2Q', 2, HOST+p.INIT_SECONDARY))
        self.pause_request(11)
        self.vm.mem_write(other+16, bytes(8))
        self.blocked(WAIT_LOOP, 12, 12000)
        self.assertEqual(u64(self.vm, self.mailbox+16), HOST+init_callback(p.INIT_SECONDARY))

    def expect_timeout(self, phase):
        vm = self.vm
        with self.assertRaisesRegex(TimeoutError, f'SMP {self.slot} bloqué, {phase}'):
            vm.emu_start(vm.reg_read(PC), STOP, count=50000)
        self.assertEqual(self.watch.spins, self.watch.limit)
        self.assertEqual(u64(vm, RESULT), p.ON64)
        self.assertEqual(vm.mem_read(CORE_DATA+32*self.cpu, 4), struct.pack('<I', 2))
        self.assertFalse(self.entries)

    def test_init_not_accepted(self):
        self.publish_init(8)
        self.expect_timeout('réception de hv_init_secondary')
        self.check_waiting()

    def test_init_not_finished(self):
        self.pause_request(9)
        self.expect_timeout('fin de hv_init_secondary')
        self.check_waiting()

    def test_launch_not_accepted(self):
        self.pause_request(11)
        self.initialize_secondary()
        vm = self.vm
        self.until(vm.reg_read(PC), HOST+POLL)
        self.expect_timeout('réception de hv_enter_secondary')
        # La seconde publication a déjà inscrit le CPU dans le masque invité.
        self.assertEqual(u64(vm, IN_GUEST), self.mask | 1 << self.slot)
        self.assertEqual(vm.mem_read(STARTED+self.slot, 1), b'\x01')
        self.assertEqual(u64(vm, self.mailbox+16), HOST+p.ENTER_SECONDARY)
        self.assertEqual(len(self.messages), 2)

    def test_wfi_restored(self):
        self.vm.mem_write(SECONDARY, struct.pack('<Q', self.stage.guest_hcr & ~(1 << 13)))
        self.pause_request(8)
        self.finish_request(self.initialize_secondary())

    def test_wrong_root(self):
        self.vm.mem_write(SECONDARY+24, bytes(8))
        self.pause_request(11)
        with self.assertRaisesRegex(ValueError, 'VTTBR_EL2'):
            self.initialize_secondary()
        self.check_waiting()

    def test_boot_tick_on_secondary(self):
        self.vm.mem_write(TICK+32, struct.pack('<Q', self.stage.interval))
        self.pause_request(4)
        with self.assertRaisesRegex(ValueError, 'routage ou cadence secondaire'):
            self.initialize_secondary()
        self.check_waiting()


if __name__ == '__main__':
    Secondary.ref = Path(sys.argv.pop(1))
    Secondary.fd = Path(sys.argv.pop(1)).read_bytes()
    unittest.main()
