"""Concurrence et IPI retardées sur l'image de laboratoire t6040-parallel."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, 'scripts')
from mu_layout import use_rendezvous
INFLIGHT = '--inflight' in sys.argv
if INFLIGHT:
    sys.argv.remove('--inflight')
use_rendezvous(parallel=True, inflight=INFLIGHT)

import smp_recovery as r
import test_mu_psci as p
import test_mu_secondary as smp
from parallel_profile import Inflight, Parallel
from test_mu_active import ActiveClock, PARK
from test_mu_parallel import Shared, hook
from mu_boot import BASE, arm, platform_vm, uni
from mu_console import PC
from mu_handoff import HOST, RESULT, STOP, call, load_host, relocate
from mu_init import CORE_DATA
from mu_start import MPIDR, STARTED, X0
from mu_stop import ACTIVE, OBSERVED
from mu_sync import IN_GUEST, u64

SMC, RESERVE, CAS = 0x9c0, HOST+0x780a8, HOST+0x7810c
TARGET = p.SLOTS[11]
Profile = Inflight if INFLIGHT else Parallel
LR, SP = arm.UC_ARM64_REG_LR, arm.UC_ARM64_REG_SP


class Contention(unittest.TestCase):
    def test_native_cpu_on(self):
        def source(name, digest):
            data = (Overlap.ref/'m1n1_windows/src'/name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
            return data.decode()

        digest = ('0ef117ae67975cc3d5ee44b7c0166fda00e898c21b6572244b30e5acb40b1deb' if INFLIGHT else
                  'a59bfbde605009b0c49b1dac4450f18f71e79f289e00b5b66467a91e39380e98')
        smp = source('smp_start.h', digest)
        psci = source('psci_t6040.h', '02e423f9ec2f78acb06ecd4478fb576adf85eb478cb7c9eacce7184323d6383d')
        end = 'enum { OB_RUNNING' if INFLIGHT else 'OB_CODE int ob_start_checked'
        code = smp[smp.index('OB_CODE bool ob_reserve'):smp.index(end)]
        code += psci[psci.index('static affinity_info_state_t ob_read_affinity'):]
        with tempfile.TemporaryDirectory(dir='build') as tmp:
            out = Path(tmp)/'contend'
            (Path(tmp)/'parallel.inc').write_text(code)
            subprocess.run(['cc', '-std=c11', '-O2', '-pthread', '-Wall', '-Wextra', '-Werror',
                            '-UNDEBUG', '-Iport', '-I', tmp, 'tests/psci_contend.c', '-o', out],
                           check=True)
            subprocess.run([out], timeout=10, check=True)


class Overlap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load_host(cls.ref, Profile.profile)

    def setUp(self):
        self.shared = Shared()
        vm = self.vm = platform_vm(bytes(4096), True, model=Profile.cpu_model, shared=self.shared)
        relocate(vm, self.image, Profile.profile)
        self.stage = Profile(vm)
        self.clock = ActiveClock(vm)
        self.events = []
        self.timeout = self.isolate = self.receiver = None
        vm.mem_write(STARTED, b'\1\1'+bytes(22))
        vm.mem_write(IN_GUEST, struct.pack('<Q', 3))
        vm.mem_write(CORE_DATA+32, bytes(4))
        vm.mem_write(r.GATES+4, struct.pack('<I', 11))
        for slot in p.SLOTS[2:]:
            vm.mem_write(MPIDR+64*slot+8, struct.pack('<Q', 1))
        self.peer = self.engine(1)
        for engine in (vm, self.peer):
            hook(engine, self.send, HOST+r.SIGNAL)
            engine.ctl_flush_tb()
        self.assertEqual(vm.mem_read(CAS, 4), struct.pack('<I', 0x88e8fd2a))

    def engine(self, slot):
        vm = self.shared.core(self.stage)
        vm.cpr_write(*p.TPIDR, slot)
        vm.reg_write(SP, HOST+0xd00000+slot*0x4000)
        self.clock.attach(vm)
        return vm

    def send(self, vm, pc, size, data):
        slot = vm.reg_read(X0)
        phase, _ = r.signal(vm, slot, self.timeout or 0)
        self.events.append((slot, phase))
        if self.receiver and self.timeout == phase:
            self.receiver(slot, phase)
        if self.isolate == phase:
            vm.mem_write(ACTIVE, struct.pack('<I', 1))

    def prepare(self, vm, fid, cpu, entry, arg):
        addr = RESULT+vm.cpr_read(*p.TPIDR)*4096
        vm.mem_write(addr, struct.pack('<4Q', fid, self.stage.affinities[cpu], entry, arg))
        vm.reg_write(X0, addr)
        vm.reg_write(LR, STOP)
        return addr

    def result(self, vm, addr):
        self.assertEqual(vm.reg_read(PC), STOP)
        self.assertEqual(vm.reg_read(X0), 1)
        return struct.unpack('<q', vm.mem_read(addr, 8))[0]

    def request(self, vm, fid, cpu=11, entry=0, arg=0):
        addr = self.prepare(vm, fid, cpu, entry, arg)
        call(vm, SMC, addr, limit=200000)
        return self.result(vm, addr)

    def pause(self, vm, cpu, pc, arg):
        addr = self.prepare(vm, p.ON64, cpu, BASE, arg)
        watch = vm.hook_add(uni.UC_HOOK_CODE, lambda v, *_: v.emu_stop(), begin=pc, end=pc)
        try:
            vm.emu_start(HOST+SMC, STOP, count=100000)
            self.assertEqual(vm.reg_read(PC), pc)
        finally:
            vm.hook_del(watch)
        return addr

    def resume(self, vm, addr):
        vm.emu_start(vm.reg_read(PC), STOP, count=200000)
        return self.result(vm, addr)

    def launch(self, slot):
        return struct.unpack('<5Q', self.vm.mem_read(r.LAUNCH+40*slot, 40))

    def test_stale_off(self):
        loser = self.pause(self.vm, 11, RESERVE, 77)
        self.assertEqual(self.request(self.peer, p.ON32, 11, 0x200000, 99), 0)
        self.assertEqual(self.resume(self.vm, loser), -5)
        self.assertEqual(self.launch(TARGET), (0x200000, 99, 0, 0, 0))
        self.assertEqual(self.events, [(TARGET, n) for n in (4, 6, 8)])

    def test_preparing(self):
        winner = self.pause(self.vm, 11, CAS+4, 33)
        self.assertEqual(r.gate(self.vm, TARGET), 1)
        self.assertEqual(self.vm.mem_read(CORE_DATA+32*11, 4), struct.pack('<I', 1))
        self.assertEqual(self.request(self.peer, p.INFO64), 2)
        self.assertEqual(self.request(self.peer, p.ON64, 11, BASE+8, 77), -5)
        self.assertEqual(self.resume(self.vm, winner), 0)
        self.assertEqual(self.launch(TARGET), (BASE, 33, 0, 0, 0))

    def test_stale_after_timeout(self):
        loser = self.pause(self.vm, 11, RESERVE, 77)
        self.timeout = 6
        self.assertEqual(self.request(self.peer, p.ON64, 11, BASE, 99), -6)
        self.assertEqual(self.resume(self.vm, loser), -3)
        self.assertEqual(self.request(self.vm, p.INFO64), 1)
        self.assertEqual(self.launch(TARGET)[1], 99)
        self.assertEqual(r.gate(self.vm, TARGET), 6)

    def test_bad_address_before_reservation(self):
        self.assertEqual(self.request(self.vm, p.ON64, 11, 1 << 44), -9)
        self.assertEqual(r.gate(self.vm, TARGET), 0)
        self.assertEqual(self.request(self.peer, p.ON64, 11, BASE), 0)

    def test_same_target(self):
        barrier = threading.Barrier(2, timeout=5)

        def contend(vm, arg):
            addr = self.pause(vm, 11, CAS, arg)
            self.assertEqual(vm.reg_read(X0+9), r.GATES+4*TARGET)
            barrier.wait()
            # Comme pour LDSETAL, les moteurs Unicorn distincts n’assurent
            # pas l’indivisibilité inter-moteurs. Isoler la seule instruction CASAL.
            with self.shared.mask_lock:
                vm.emu_start(CAS, STOP, count=1)
                self.assertEqual(vm.reg_read(PC), CAS+4)
            barrier.wait()
            return self.resume(vm, addr), arg

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(contend, vm, arg) for vm, arg in [(self.vm, 17), (self.peer, 22)]]
            results = dict(j.result() for j in jobs)
        self.assertEqual(set(results), {0, -5})
        self.assertEqual(self.events, [(TARGET, n) for n in (4, 6, 8)])
        self.assertEqual(self.launch(TARGET), (BASE, results[0], 0, 0, 0))

    def test_two_targets(self):
        barrier = threading.Barrier(2, timeout=5)

        def start(vm, cpu):
            addr = self.pause(vm, cpu, CAS, cpu)
            barrier.wait()
            self.assertEqual(self.resume(vm, addr), 0)
            return threading.get_ident()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(start, vm, cpu) for vm, cpu in [(self.vm, 10), (self.peer, 11)]]
            self.assertEqual(len({j.result() for j in jobs}), 2)
        for cpu in (10, 11):
            slot = p.SLOTS[cpu]
            self.assertEqual([n for s, n in self.events if s == slot], [4, 6, 8])
            self.assertEqual(self.launch(slot), (BASE, cpu, 0, 0, 0))
            self.assertEqual(self.request(self.vm, p.INFO64, cpu), 2)

    def test_quarantine_during_reservation(self):
        addr = self.pause(self.vm, 11, CAS+4, 55)
        self.vm.mem_write(ACTIVE, struct.pack('<I', 1))
        self.assertEqual(self.resume(self.vm, addr), -3)
        self.assertEqual(self.request(self.peer, p.ON64, 10, BASE), -3)
        self.assertEqual(self.events, [])
        self.assertEqual(self.launch(TARGET), (0,)*5)

    def interrupted(self, phase):
        self.isolate = phase
        self.assertEqual(self.request(self.vm, p.ON64, 11, BASE), -6)
        self.assertEqual(self.events, [(TARGET, n) for n in (4, 6, 8) if n <= phase])
        self.assertEqual(self.request(self.peer, p.INFO64), 1)
        self.assertEqual(u64(self.vm, IN_GUEST), 3)

    def test_late_mmu_after_ack(self):
        self.delayed(5)

    def test_late_init_after_ack(self):
        self.delayed(7)

    def delayed(self, phase):
        self.timeout = phase
        self.assertEqual(self.request(self.vm, p.ON64, 11, BASE, 22), -6)
        self.assertEqual(r.gate(self.vm, TARGET), phase)
        vm = self.engine(TARGET)
        box = MPIDR+64*TARGET
        flag, callback = struct.unpack('<2Q', vm.mem_read(box+8, 16))
        self.assertNotEqual(callback, 0)
        vm.reg_write(X0+19, box)
        # Reprendre la boucle SMP après le délai, sans matériel AIC.
        hook(vm, lambda v, *_: v.reg_write(PC, HOST+smp.ACCEPT), HOST+smp.ACK)
        hook(vm, lambda v, *_: v.emu_stop(), PARK, callback, HOST+smp.INVOKE)
        # Les phases impaires ont déjà acquitté la commande. Reprendre au
        # contrôle précédant BLR, sans incrémenter le compteur une seconde fois.
        after_ack = bool(phase % 2)
        vm.reg_write(X0+23, callback)
        start = HOST+smp.INVOKE-12 if after_ack else HOST+smp.RECEIVE
        vm.emu_start(start, STOP, count=50000)
        self.assertEqual(vm.reg_read(PC), PARK)
        self.assertEqual(u64(vm, box+8), flag+int(not after_ack))
        self.assertEqual(u64(vm, box+16), callback)
        self.assertEqual(u64(vm, OBSERVED), 1 << TARGET)
        self.assertEqual(u64(vm, IN_GUEST), 3)
        self.assertEqual(self.request(self.peer, p.ON64, 11, BASE+4, 88), -3)
        self.assertEqual(self.launch(TARGET), (BASE, 22, 0, 0, 0))

    def suspend_work(self, slot, phase):
        # Laisser le vrai destinataire acquitter, puis suspendre le moteur.
        vm = self.engine(slot)
        box = MPIDR+64*slot
        vm.reg_write(X0+19, box)
        hook(vm, lambda v, *_: v.reg_write(PC, HOST+smp.ACCEPT), HOST+smp.ACK)
        body = HOST+(0x503b8 if phase == 4 else p.INIT_SECONDARY)
        stop = HOST+smp.INVOKE if self.before else body
        secondary = None
        if not self.before and phase == 6:
            # Exécuter le prologue réel et suspendre dans hv_init_secondary.
            secondary = smp.Secondary()
            secondary.stage = self.stage
            secondary.gxf = stop = smp.gxf_entry(self.ref, self.image)
            secondary.gxf_calls, secondary.trace, secondary.apple = 0, [], []
            vm.mem_write(smp.SECONDARY, struct.pack('<2Q', self.stage.guest_hcr, self.stage.hacr))
            hook(vm, lambda v, *_: v.reg_write(PC, v.reg_read(LR)),
                 HOST+Profile.profile.debug, HOST+Profile.profile.kick)
        flag = u64(vm, box+8)
        watch = vm.hook_add(uni.UC_HOOK_CODE, lambda v, *_: v.emu_stop(), begin=stop, end=stop)
        vm.emu_start(HOST+smp.RECEIVE, STOP, count=10000)
        vm.hook_del(watch)
        self.assertEqual(vm.reg_read(PC), stop)
        self.assertEqual(u64(vm, box+8), flag+1)
        self.assertEqual(r.gate(vm, slot), 1 if self.before else 16)
        self.assertEqual(vm.mem_read(STARTED+slot, 1), bytes(1))
        self.pending[slot] = (vm, body, secondary, bytes(vm.mem_read(box+8, 48)))

    def finish_work(self, cpu, phase, mask):
        slot = p.SLOTS[cpu]
        vm, body, secondary, packet = self.pending[slot]
        # MMU hôte simulée. Pour hv_init_secondary, exécuter la suite du
        # corps compilé en simulant les seuls accès de plateforme habituels.
        if secondary:
            vm.hook_add(uni.UC_HOOK_CODE, secondary.system, begin=HOST, end=HOST+smp.TEXT_SIZE-1)
        start = vm.reg_read(PC) if vm.reg_read(PC) != body else vm.reg_read(LR)
        hook(vm, lambda v, *_: v.emu_stop(), PARK, body, HOST+smp.CLEAR)
        vm.ctl_flush_tb()
        vm.emu_start(start, STOP, count=10000)
        self.assertEqual(vm.reg_read(PC), PARK)
        if secondary:
            self.assertEqual(secondary.gxf_calls, 1)
            self.assertEqual(secondary.apple, smp.APPLE)
            self.assertEqual(secondary.trace[-1], (smp.CTL, 1))
        self.assertEqual(vm.mem_read(STARTED+slot, 1), bytes(1))
        self.assertEqual(vm.mem_read(MPIDR+64*slot+8, 48), packet)
        self.assertEqual(r.gate(vm, slot), phase+1)
        self.assertEqual(u64(vm, OBSERVED), mask)
        self.assertEqual(u64(vm, IN_GUEST), 3)
        self.assertEqual(self.request(self.peer, p.INFO64, cpu), 1)
        self.assertEqual(self.request(self.peer, p.ON64, cpu, BASE+8, 101), -3)
        self.assertEqual(self.launch(slot), (BASE, cpu, 0, 0, 0))

    def expire_work(self, cases):
        self.receiver = self.suspend_work
        self.pending = {}
        expected = []
        for cpu, phase, before in cases:
            self.before, self.timeout = before, phase
            self.assertEqual(self.request(self.vm, p.ON64, cpu, BASE, cpu), -6)
            self.assertEqual(r.gate(self.vm, p.SLOTS[cpu]), phase+1)
            expected.extend((p.SLOTS[cpu], n) for n in range(4, phase+1, 2))
        self.assertEqual(u64(self.vm, OBSERVED), 0)
        mask = 0
        for cpu, phase, _ in reversed(cases):
            mask |= 1 << p.SLOTS[cpu]
            self.finish_work(cpu, phase, mask)
        self.assertEqual(self.events, expected)
        self.receiver = self.timeout = None
        self.assertEqual(self.request(self.peer, p.ON64, 2, BASE, 2), 0)
        self.assertEqual(self.events[len(expected):], [(p.SLOTS[2], n) for n in (4, 6, 8)])

    if INFLIGHT:
        def test_reverse_work(self):
            self.expire_work([(8, 4, True), (9, 6, False), (10, 4, False), (11, 6, True)])


if INFLIGHT:
    for label, phase in [('mmu', 4), ('init', 6)]:
        for point, before in [('before', True), ('during', False)]:
            setattr(Overlap, f'test_{point}_{label}_work',
                    lambda self, n=phase, b=before: self.expire_work([(11, n, b)]))


for name, step in [('mmu', 4), ('init', 6), ('entry', 8)]:
    setattr(Overlap, 'test_late_'+name, lambda self, n=step: self.delayed(n))
    setattr(Overlap, 'test_quarantine_'+name, lambda self, n=step: self.interrupted(n))

if __name__ == '__main__':
    Overlap.ref = Path(sys.argv.pop(1))
    unittest.main()
