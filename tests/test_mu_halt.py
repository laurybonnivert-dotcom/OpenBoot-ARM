"""Arrêt demandé depuis Mu, confirmé uniquement par la cible en EL2."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import struct
import sys

import smp_recovery as r
import test_mu_psci as p
from test_mu_active import Active, Eleven, LDSETAL, PARK, COMMITTED
from test_mu_parallel import Shared, hook
from test_mu_smc import ROUTE
from mu_boot import arm, require
from mu_console import Console, PC, PS
from mu_handoff import ERET, HOST, SAVED_SP, main
from mu_init import CORE_DATA
from mu_layout import site
from mu_retry import RETURN, VECTOR
from mu_stage2 import HCR
from mu_start import STARTED, X0
from mu_stop import ACTIVE, OBSERVED
from mu_sync import check_lock, u64

HALT, IPI = 0xc200ff01, HOST+site(0x1164)
REQUESTED, HALTED = 13, 15


class Halt(Active):
    trace_prefix = 'mu-halt.'
    profile = replace(Active.profile, manifest='audit/t6040-halt.sha256', begin=0x8bad0, end=0x91020)


def signal(vm):
    slot = vm.reg_read(X0)
    require(r.gate(vm, slot) == REQUESTED, 'IPI avant demande')
    vm.reg_write(PC, vm.reg_read(arm.UC_ARM64_REG_LR))
    return slot


class Stop(Eleven):
    def __init__(self, stage, ref, image, mode):
        self.withheld = mode == 'unconfirmed'
        super().__init__(stage, ref, image, 'silent' if self.withheld else mode)
        self.ipis = []
        hook(self.vm, self.interrupt, IPI)

    def interrupt(self, vm, pc, size, data):
        require(self.request == (HALT, self.stage.affinities[11], 0, 0), 'cible de la commande')
        self.ipis.append(signal(vm))

    def resume(self):
        c = self.cores[11]
        vm = c.vm
        if self.mode == 'publishing':
            require(vm.reg_read(PC) == LDSETAL+4, 'publication déjà terminée')
            c.until(LDSETAL+4, PARK)
            require(ERET not in c.entries, 'entrée malgré la demande')
        else:
            require(vm.reg_read(PC) == c.page and vm.reg_read(PS) & 31 == 5, 'cible hors EL1')
            # Modéliser la livraison de la FIQ, puis exécuter le vecteur compilé.
            vm.cpr_write(3, 4, 4, 0, 0, vm.reg_read(PS))
            vm.cpr_write(3, 4, 4, 0, 1, c.page)
            vm.reg_write(PS, 0x3c9)
            vm.reg_write(arm.UC_ARM64_REG_SP, u64(vm, HOST+SAVED_SP+8*c.slot))
            vm.cpr_write(*HCR, vm.cpr_read(*HCR))
            c.until(VECTOR+0x500, PARK)
        require(vm.reg_read(PS) & 0x3cf == 0x3c9 and r.gate(vm, c.slot) == HALTED,
                'retrait EL2 incomplet')
        self.mask &= ~(1 << c.slot)

    def observe(self, vm, pc, size, data):
        if pc == RETURN and self.path and self.request[0] == HALT:
            require(self.path == list(ROUTE[:-2]) and self.ipis == [p.SLOTS[11]],
                    'trajet SMC privé')
            require(vm.cpr_read(3, 4, 4, 0, 1) == self.site+4, 'reprise SMC')
            self.calls.append((*self.request, struct.unpack('<q', vm.mem_read(self.ctx, 8))[0]))
            check_lock(vm, False, self.mask)
            self.path.clear()
            return
        if pc == ROUTE[0] and len(self.calls) == 52 and not self.withheld:
            require(not u64(vm, OBSERVED) and r.gate(vm, p.SLOTS[11]) == REQUESTED,
                    'arrêt déclaré sans la cible')
            self.resume()
        super().observe(vm, pc, size, data)

    def run(self, entry):
        with ThreadPoolExecutor(max_workers=11) as self.pool:
            Console.run(self, entry)
        vm = self.vm
        target = self.stage.affinities[11]
        before = 2 if self.mode == 'publishing' else 0
        expected = [(p.ON64, aff, self.cores[i].page, self.cores[i].page, 0)
                    for aff, i in self.targets.items()]
        expected += [(p.INFO64, aff, 0, 0, 2) for aff in self.targets]
        expected += [(p.INFO64, aff, 0, 0, before if i == 11 else 0)
                     for aff, i in self.targets.items()]
        expected.append((HALT, target, 0, 0, 0))
        polls = [before]*4 if self.withheld else [before, 1]
        expected.extend((p.INFO64, target, 0, 0, state) for state in polls)
        require(self.calls[17:] == expected and not self.path, 'réponses PSCI et arrêt')
        marker = b'OB_MU_UNCONFIRMED' if self.withheld else b'OB_MU_STOPPED'
        require(self.tx.count(marker) == 1 and b'Shell>' in self.tx.split(marker)[1] and
                b'start failed: Time out' in self.tx, 'verdict EFI')
        for i, c in self.cores.items():
            off = i == 11 and not self.withheld
            gate = COMMITTED if i != 11 else HALTED if off else REQUESTED
            require(r.gate(vm, c.slot) == gate and
                    vm.mem_read(CORE_DATA+32*i, 4) == struct.pack('<I', off) and
                    vm.mem_read(STARTED+c.slot, 1) == bytes([not off]) and
                    u64(vm, c.page+16) == (0 if i == 11 else c.page), 'état secondaire')
        self.stage.expected_parked = 0 if self.withheld else 1 << p.SLOTS[11]
        self.stage.final_mask = self.mask
        require(u64(vm, OBSERVED) == self.stage.expected_parked and
                vm.mem_read(ACTIVE, 4) == bytes(4), 'arrêt global ou mauvaise cible')
        check_lock(vm, False, self.mask)
        print(len(self.calls), 'SMC depuis Mu,', marker.decode(), self.mode, 'états', polls)


if __name__ == '__main__':
    mode = sys.argv.pop(1)
    if mode not in ('publishing', 'silent', 'unconfirmed'):
        raise SystemExit('Mode attendu parmi publishing, silent, unconfirmed')
    main(stage2=Halt, probe_args=('--halt',), shared=Shared(),
         console_factory=lambda *args: Stop(*args, mode))
