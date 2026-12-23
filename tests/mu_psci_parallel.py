"""Dix appels SMC simultanés depuis les moteurs EL1 après le retour de Mu."""
from concurrent.futures import ThreadPoolExecutor
from copy import copy
import struct
import threading

import smp_recovery as r
import test_mu_psci as p
import test_rv_quarantine as q
from mu_isolate import Isolate, enter
from test_mu_halt import REQUESTED
from mu_boot import require, uni
from mu_console import PC, PS
from mu_handoff import HOST
from mu_init import CORE_DATA
from mu_retry import VECTOR
from mu_start import ELRSR, X0
from mu_sync import REGS, check_lock, u64


class Simultaneous(Isolate):
    send, log = 0x5a76c, 0x60484

    def issue_smc(self, i):
        c = self.cores[i]
        vm = c.vm
        require(vm.reg_read(PS) & 31 == 5 and vm.cpr_read(*p.TPIDR) == c.slot, 'appelant EL1')
        # Réutiliser le SMC de la sonde EFI avec les arguments du banc.
        require(vm.mem_read(self.site, 4) == struct.pack('<I', 0xd4000003), 'site SMC')
        # Le banc démarre chaque moteur au milieu de la boucle SMP, après
        # l’installation initiale de VBAR_EL2 par m1n1.
        vm.cpr_write(3, 4, 12, 0, 0, VECTOR)
        local = copy(self.stage.host)
        local.shadow = local.shadow.copy()
        local.seen = set()
        for off, op in REGS.items():
            vm.hook_add(uni.UC_HOOK_CODE, local.system, op, begin=HOST+off, end=HOST+off)

        def empty(cpu, pc, size, data):
            cpu.reg_write(X0+8, 0xff)
            cpu.reg_write(PC, pc+4)

        require(vm.mem_read(HOST+ELRSR, 4) == struct.pack('<I', 0xd53ccba8), 'lecture ELRSR')
        vm.hook_add(uni.UC_HOOK_CODE, empty, begin=HOST+ELRSR, end=HOST+ELRSR)
        args = (p.INFO64, self.stage.affinities[11], 0, 0) if i % 2 else (
            p.ON64, self.stage.affinities[11], c.page, i)
        for reg, value in enumerate(args):
            vm.reg_write(X0+reg, value)
        vm.ctl_flush_tb()
        try:
            c.until(self.site, HOST+p.SMC)
        except uni.UcError as exc:
            raise RuntimeError(f'CPU {i} avant PSCI, PC {vm.reg_read(PC):#x}') from exc
        require(vm.cpr_read(3, 4, 5, 2, 0) == 0x5e000000 and
                vm.cpr_read(3, 4, 4, 0, 1) == self.site, 'syndrome ou site SMC')
        require(vm.reg_read(PS) & 31 == 9 and
                struct.unpack('<4Q', vm.mem_read(vm.reg_read(X0), 32)) == args, 'arguments PSCI')
        self.ready.wait()
        c.until(HOST+p.SMC, self.site+4)
        require(vm.reg_read(PS) & 31 == 5 and
                vm.reg_read(X0) == (0 if i % 2 else (1 << 64)-4), 'réponse PSCI')
        return threading.get_ident()

    def isolate(self):
        vm = self.vm
        launch = r.LAUNCH + 40*q.TARGET
        initial = bytes(vm.mem_read(launch, 40))
        self.ready = threading.Barrier(10, timeout=8)
        with ThreadPoolExecutor(max_workers=10) as pool:
            require(len(set(pool.map(self.issue_smc, range(1, 11)))) == 10, 'moteur réutilisé')
        check_lock(vm, False, self.mask)
        require(vm.mem_read(launch, 40) == initial and r.gate(vm, q.TARGET) == REQUESTED,
                'contexte réécrit pendant STOP_REQUESTED')
        print('10 SMC EL1 simultanés, 5 ON et 5 ALREADY_ON')
        def snapshot(i):
            c = self.cores[i]
            return (bytes(vm.mem_read(r.LAUNCH+40*c.slot, 40)), bytes(vm.mem_read(c.page, 4096)))

        saved = {i: snapshot(i) for i in self.missing}
        super().isolate()
        remaining = self.absent
        for i in reversed(self.missing):
            c = self.cores[i]
            target = c.vm
            pc = target.reg_read(PC)
            require(pc == (c.page if i == 11 else self.site+4), 'position EL1 avant FIQ')
            target.cpr_write(3, 4, 4, 0, 0, target.reg_read(PS))
            target.cpr_write(3, 4, 4, 0, 1, pc)
            enter(target, c.slot)
            c.until(VECTOR+0x500, HOST+q.PARK)
            remaining &= ~(1 << c.slot)
            check_lock(vm, False, remaining)
            require(u64(vm, q.MISSING) == self.absent and
                    u64(vm, q.OBSERVED) == self.mask & ~remaining, 'masque après FIQ tardive')
            for j in self.missing:
                slot = p.SLOTS[j]
                require(r.gate(vm, slot) == REQUESTED and snapshot(j) == saved[j] and
                        vm.mem_read(q.STARTED+slot, 1) == b'\1' and
                        vm.mem_read(CORE_DATA+32*j, 4) == bytes(4), f'faux retrait du CPU {j}')
            print(f'FIQ tardive du CPU {i} → WFE, {remaining.bit_count()} absent(s)')
        self.stage.check_text()
