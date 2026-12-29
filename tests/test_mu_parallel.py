"""Mu et m1n1 sur six moteurs Unicorn distincts avec des pages communes."""
from concurrent.futures import ThreadPoolExecutor
from copy import copy
import ctypes
from dataclasses import replace
import mmap
import struct
import sys
import threading

import test_mu_psci as p
import test_mu_secondary as smp
import smp_recovery as r
from test_mu_smc import Firmware, PSCI, ROUTE, SMC
from mu_boot import RAM, END, arm, require, uni
from mu_console import Console, PC, PS
from mu_handoff import ENTER, ERET, HOST, main
from mu_init import CORE_DATA
from mu_retry import DISPATCH, RETURN
from mu_stage2 import HCR, POOL
from mu_start import MPIDR, STARTED, X0
from mu_stop import ACTIVE, OBSERVED, TEXT_SIZE
from mu_sync import check_lock, IN_GUEST, u64

CPUS = range(7, 12)
FREQ = (3, 3, 14, 0, 0)
NOW, ENTRY_WAIT, EXPIRED = HOST+0xba8, 9, 10
PARK = HOST+0x1b680
LDSETAL = HOST+0x77d8c


class Pending(Firmware):
    trace_prefix = 'mu-parallel.'
    profile = replace(r.PROFILE, manifest='audit/t6040-pending.sha256', begin=0x8bad8, end=0x91028)


class Clock:
    """Laisser m1n1 calculer le délai. Seule la lecture du compteur est pilotée."""
    counter_pc = NOW

    def __init__(self, vm):
        self.hz = vm.cpr_read(*FREQ)
        self.now = 17
        require(self.hz > 0, 'fréquence du compteur')
        self.attach(vm)

    def attach(self, vm):
        require(vm.cpr_read(*FREQ) == self.hz and u64(vm, self.counter_pc) == 0xd65f03c0d53be020,
                'compteur physique inattendu')
        vm.hook_add(uni.UC_HOOK_CODE, self.read, begin=self.counter_pc, end=self.counter_pc)

    def read(self, vm, pc, size, data):
        vm.reg_write(X0, self.now)
        vm.reg_write(PC, pc+4)


class Shared:
    extra_regions = ()

    def __init__(self):
        self.regions = {}
        self.mask_lock = threading.Lock()

    def map(self, vm, address, length):
        if address not in (HOST, POOL, RAM, END-0x10000000) + self.extra_regions:
            vm.mem_map(address, length)
            return
        buf = mmap.mmap(-1, length)
        ptr = ctypes.addressof(ctypes.c_char.from_buffer(buf))
        self.regions[address] = (buf, ptr)
        vm.mem_map_ptr(address, length, uni.UC_PROT_ALL, ptr)

    def core(self, stage):
        vm = uni.Uc(uni.UC_ARCH_ARM64, uni.UC_MODE_ARM)
        vm.ctl_set_cpu_model(stage.cpu_model)
        vm.shared_ram = self
        for address, (buf, ptr) in self.regions.items():
            vm.mem_map_ptr(address, len(buf), uni.UC_PROT_ALL, ptr)
        vm.mem_protect(HOST, TEXT_SIZE, uni.UC_PROT_READ | uni.UC_PROT_EXEC)
        vm.cpr_write(3, 6, 1, 1, 0, 0x401)
        vm.reg_write(PS, 0x3c9)
        vm.cpr_write(*HCR, 1 << 31)
        return vm


def hook(vm, fn, *addresses):
    for pc in addresses:
        vm.hook_add(uni.UC_HOOK_CODE, fn, begin=pc, end=pc)


class Core(smp.Secondary):
    bounded = True

    def setup_cpu(self, cpu, client, page):
        self.cpu, self.slot, self.page = cpu, p.SLOTS[cpu], page
        self.stage = copy(client.stage)
        vm = self.vm = self.stage.vm = client.vm.shared_ram.core(client.stage)
        self.stack = HOST+0xd00000+self.slot*0x4000
        self.mailbox = MPIDR+64*self.slot
        self.messages, self.entries = [], []
        self.gxf = client.gxf
        self.mask = u64(vm, IN_GUEST)
        client.clock.attach(vm)
        hook(vm, self.stage.host.quiet, HOST+self.stage.profile.debug, HOST+self.stage.profile.kick)
        hook(vm, self.transport, *(HOST+off for off in (p.FLUSH, smp.ACK, p.ENTER_SECONDARY, ENTER, ERET)))
        if page is not None:  # Seule la sonde EFI réserve une page de contrôle.
            self.assertEqual(u64(vm, page+16), 0)

    def receive(self, phase, packet):
        self.messages.append((self.slot, *packet))
        if phase == 6:
            self.check_waiting()
            self.receive_init()
            self.secondary = self.initialize_secondary()
        else:
            self.accepted = self.receive_launch(self.secondary)

    def launch(self, barrier):
        vm = self.vm
        vm.context_restore(self.accepted)
        vm.ctl_flush_tb()
        self.assertEqual(vm.cpr_read(*p.TPIDR), self.slot)
        self.assertEqual(u64(vm, self.page+16), 0)
        if barrier is None:
            self.until(HOST+smp.INVOKE, PARK)
            self.assertEqual(self.entries, [p.ENTER_SECONDARY])
            self.assertEqual(u64(vm, self.page+16), 0)
            return

        def meet(engine, pc, size, data):
            if pc == self.page:
                self.assertEqual(engine.reg_read(PS) & 31, 5)
                self.assertEqual(engine.reg_read(X0), self.page)
            barrier.wait(timeout=8)

        # Tous à l'entrée de m1n1, puis tous en EL1 avant la première écriture.
        hook(vm, meet, HOST+p.ENTER_SECONDARY, self.page)
        # Unicorn sans CF_PARALLEL décompose LDSETAL en lecture et écriture.
        # Rendre cette seule instruction indivisible, sans fabriquer le masque.
        self.until(HOST+smp.INVOKE, LDSETAL)
        self.assertEqual(vm.mem_read(LDSETAL, 4), struct.pack('<I', 0xf8e83128))
        self.assertEqual((vm.reg_read(X0+9), vm.reg_read(X0+8)), (IN_GUEST, 1 << self.slot))
        with vm.shared_ram.mask_lock:
            self.until(LDSETAL, LDSETAL+4)
        self.until(LDSETAL+4, self.page+4)
        self.assertEqual(self.entries, [p.ENTER_SECONDARY, ENTER, ERET])
        self.assertEqual(u64(vm, self.page+16), self.page)
        return threading.get_ident()


class Batch(Console):
    cpus = CPUS
    core_type = Core
    clock_type = Clock

    def __init__(self, stage, ref, image, late):
        vm = stage.vm
        super().__init__(vm)
        self.stage, self.late = stage, late
        self.clock = self.clock_type(vm)
        self.gxf = smp.gxf_entry(ref, image)
        self.cores = {}
        self.path, self.calls = [], []
        self.pending_seen = set()
        self.mask = 1
        self.targets = {stage.affinities[i]: i for i in self.cpus}
        for cpu in self.cpus:
            vm.mem_write(MPIDR+64*p.SLOTS[cpu]+8, struct.pack('<Q', 1))
        hook(vm, self.observe, *ROUTE, HOST+r.SIGNAL)
        vm.ctl_flush_tb()

    def launch(self):
        vm = self.vm
        group = [c for i, c in self.cores.items() if not (self.late and i == 11)]
        for core in self.cores.values():
            require(r.gate(vm, core.slot) == ENTRY_WAIT and not u64(vm, core.page+16),
                    'admission avant la barrière')
        barrier = threading.Barrier(len(group))
        with ThreadPoolExecutor(max_workers=len(group)) as pool:
            threads = set(pool.map(lambda c: c.launch(barrier), group))
        require(len(threads) == len(group), 'moteur secondaire réutilisé')
        self.mask |= sum(1 << c.slot for c in group)
        check_lock(vm, False, self.mask)
        if self.late:
            self.clock.now += self.clock.hz

    def observe(self, vm, pc, size, data):
        if self.stage.step < len(self.stage.path):
            return
        require(vm.reg_read(PS) & 31 == 9, 'appel hors EL2h')
        if pc == HOST+r.SIGNAL:
            require(self.path == list(ROUTE[:-1]) and self.request[0] == p.ON64, 'envoi hors PSCI')
            core = self.cores[self.targets[self.request[1]]]
            phase, packet = r.signal(vm, core.slot, None)
            if phase != 4:
                core.receive(phase, packet)
            return
        self.path.append(pc)
        require(tuple(self.path) == ROUTE[:len(self.path)], 'ordre des appels SMC')
        if pc == ROUTE[0]:
            self.site = vm.cpr_read(3, 4, 4, 0, 1)
            require(vm.cpr_read(3, 4, 5, 2, 0) == 0x5e000000, 'syndrome SMC')
            self.request = tuple(vm.reg_read(X0+i) for i in range(4))
            if self.pending_seen == self.targets.keys() and self.mask == 1:
                self.launch()
        elif pc == DISPATCH:
            self.ctx = vm.reg_read(X0)
        elif pc in (SMC, PSCI):
            require(vm.reg_read(X0) == self.ctx and u64(vm, self.ctx+0x108) == self.site and
                    struct.unpack('<4Q', vm.mem_read(self.ctx, 32)) == self.request, 'contexte SMC')
            if pc == PSCI and self.request[0] == p.ON64:
                _, target, page, arg = self.request
                cpu = self.targets[target]
                require(cpu not in self.cores and page == arg and page > 0xffffffff and
                        not page % 4096 and all(c.page != page for c in self.cores.values()),
                        'cible répétée ou mauvaise page')
                self.cores[cpu] = self.core_type()
                self.cores[cpu].setup_cpu(cpu, self, page)
        elif pc == RETURN:
            require(vm.cpr_read(3, 4, 4, 0, 1) == self.site+4, 'reprise SMC')
            result = struct.unpack('<q', vm.mem_read(self.ctx, 8))[0]
            if self.request[0] == p.INFO64 and result == 2:
                self.pending_seen.add(self.request[1])
            self.calls.append((*self.request, result))
            self.check_return(vm)
            self.path.clear()

    def check_return(self, vm):
        check_lock(vm, False, self.mask)

    def run(self, entry):
        super().run(entry)
        vm = self.vm
        require(list(self.cores) == list(CPUS) and not self.path, 'lot incomplet')
        expected = [(p.ON64, target, self.cores[cpu].page, self.cores[cpu].page, 0)
                    for target, cpu in self.targets.items()]
        for pending in (True, False):
            expected.extend((p.INFO64, target, 0, 0, 2 if pending else int(self.late and cpu == 11))
                            for target, cpu in self.targets.items())
        require(self.calls[17:] == expected, 'états du lot PSCI')
        marker = b'OB_MU_FOUR_OK_ONE_OFF' if self.late else b'OB_MU_FIVE_OK'
        require(self.tx.count(marker) == 1 and b'Shell>' in self.tx.split(marker)[1] and
                (b'start failed: Time out' in self.tx) == self.late, 'verdict du shell')
        if self.late:
            self.cores[11].launch(None)
        for cpu, core in self.cores.items():
            lost = self.late and cpu == 11
            require(r.gate(vm, core.slot) == (EXPIRED if lost else 3) and
                    vm.mem_read(CORE_DATA+32*cpu, 4) == struct.pack('<I', int(lost)) and
                    vm.mem_read(STARTED+core.slot, 1) == bytes([not lost]) and
                    u64(vm, core.page+16) == (0 if lost else core.page), 'état secondaire')
        require(u64(vm, OBSERVED) == (1 << p.SLOTS[11] if self.late else 0) and
                vm.mem_read(ACTIVE, 4) == bytes(4), 'isolement incorrect')
        self.stage.expected_parked = 1 << p.SLOTS[11] if self.late else 0
        self.stage.final_mask = self.mask
        print(len(self.calls), 'SMC depuis Mu,', marker.decode())


if __name__ == '__main__':
    late = '--late' in sys.argv
    if late:
        sys.argv.remove('--late')
    main(stage2=Pending, probe_args=('--parallel',), shared=Shared(),
         console_factory=lambda *args: Batch(*args, late))
