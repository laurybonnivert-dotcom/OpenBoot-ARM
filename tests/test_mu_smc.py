"""Lancer le client PSCI de Mu et différer l'entrée du CPU 11 après CPU_ON."""
import struct
import sys

import test_mu_psci as p
import test_mu_secondary as smp
import smp_recovery as recovery
from mu_layout import site
from mu_boot import require, uni
from mu_console import Console, PS
from mu_handoff import ENTER, ERET, HOST, main
from mu_init import CORE_DATA, Init
from mu_retry import DISPATCH, ENTRY, RETURN, VECTOR
from mu_start import MPIDR, X0
from mu_sync import check_lock, u64

SMC = HOST+site(0x224d8)
PSCI = HOST+p.SMC
ROUTE = (VECTOR+0x400, ENTRY, DISPATCH, SMC, PSCI, RETURN)
CPU, SLOT = 11, p.SLOTS[11]
TARGET = 0x10203


class Firmware(Init):
    trace_prefix = 'smc.'
    final_mask = 1 | (1 << SLOT)

    def observe(self, vm, pc, size, data):
        # Après PrePi, le même vecteur dessert les appels SMC de la sonde.
        if self.step < len(self.path):
            super().observe(vm, pc, size, data)

    def system(self, vm, pc, size, op):
        if not vm.cpr_read(*p.TPIDR):
            super().system(vm, pc, size, op)

    def observe_start(self, vm, pc, size, data):
        if not vm.cpr_read(*p.TPIDR):
            super().observe_start(vm, pc, size, data)


class Recovered(Firmware):
    profile = recovery.PROFILE


class Client(Console):
    secondary_slot = SLOT

    def __init__(self, stage, ref, image, stalled):
        vm = stage.vm
        super().__init__(vm)
        self.stage, self.stalled = stage, stalled
        self.bounded = stage.profile == recovery.PROFILE
        self.signal = recovery.SIGNAL if self.bounded else smp.SEND
        if self.bounded:
            self.failures = recovery.Failures(vm, stage.affinities)
        else:
            self.watch = smp.SmpWatch(vm)
        self.fresh = vm.context_save()
        self.event = None
        self.path = []
        self.calls = []
        self.polls = 0
        self.page = None
        self.entered = False
        # Réutiliser les contrôles du banc SMP sans amorcer une autre machine.
        worker = self.worker = smp.Secondary()
        worker.bounded = self.bounded
        worker.vm, worker.stage = vm, stage
        worker.gxf = smp.gxf_entry(ref, image)
        worker.cpu, worker.slot = CPU, SLOT
        worker.mask = 1
        worker.stack = HOST+0xd00000+SLOT*0x4000
        worker.mailbox = MPIDR+64*SLOT
        worker.messages, worker.entries = [], []
        vm.mem_write(worker.mailbox+8, struct.pack('<Q', 1))
        for off in (p.FLUSH, p.MMU, smp.ACK, p.ENTER_SECONDARY, ENTER, ERET):
            vm.hook_add(uni.UC_HOOK_CODE, worker.transport, begin=HOST+off, end=HOST+off)
        for pc in (*ROUTE, HOST+self.signal):
            vm.hook_add(uni.UC_HOOK_CODE, self.observe, begin=pc, end=pc)
        vm.ctl_flush_tb()

    def observe(self, vm, pc, size, data):
        if self.stage.step < len(self.stage.path):
            return
        require(vm.reg_read(PS) & 31 == 9, 'appel hors EL2h')
        if pc == HOST+self.signal:
            require(self.path == list(ROUTE[:-1]) and self.request[0] == p.ON64, 'publication hors CPU_ON')
            if self.bounded and self.request[1] != TARGET:
                self.failures.publish(vm, self.request)
                return
            self.event = 'mailbox'
            vm.emu_stop()
            return
        if pc == PSCI and self.polls == 2 and not self.stalled and not self.entered:
            # Sortir de la boucle Unicorn avant de restaurer un autre contexte.
            self.event = 'resume'
            vm.emu_stop()
            return
        self.path.append(pc)
        require(tuple(self.path) == ROUTE[:len(self.path)], 'ordre du vecteur SMC')
        if pc == ROUTE[0]:
            require(vm.cpr_read(3, 4, 5, 2, 0) == 0x5e000000, 'ESR SMC #0')
            self.site = vm.cpr_read(3, 4, 4, 0, 1)
            require(vm.mem_read(self.site, 4) == struct.pack('<I', 0xd4000003), 'instruction SMC')
            self.request = tuple(vm.reg_read(X0+i) for i in range(4))
        elif pc == DISPATCH:
            self.ctx = vm.reg_read(X0)
        elif pc in (SMC, PSCI):
            require(vm.reg_read(X0) == self.ctx and u64(vm, self.ctx+0x108) == self.site,
                    'contexte de hv_exc_sync')
            require(struct.unpack('<4Q', vm.mem_read(self.ctx, 32)) == self.request, 'arguments SMC')
            if pc == PSCI and self.request[0] == p.ON64:
                _, target, entry, arg = self.request
                if self.bounded and target != TARGET:
                    require(target in self.failures.targets, 'cible hors scénario')
                    return
                require(self.page is None and target == TARGET and entry == arg and
                        entry > 0xffffffff and entry % 4096 == 0, 'cible ou répétition CPU_ON')
                require(self.worker.entries == [ENTER, ERET], 'entrée du CPU 0')
                self.worker.entries.clear()
                self.page = entry
                require(u64(vm, entry+16) == 0, 'confirmation prématurée')
        elif pc == RETURN:
            require(vm.cpr_read(3, 4, 4, 0, 1) == self.site+4, 'reprise SMC incorrecte')
            result = struct.unpack('<q', vm.mem_read(self.ctx, 8))[0]
            self.calls.append((*self.request, result))
            if self.page and self.request[0] == p.INFO64:
                self.polls += 1
            joined = self.entered if self.bounded else self.page is not None
            check_lock(vm, False, self.stage.final_mask if joined else 1)
            self.path.clear()

    def resume_secondary(self):
        vm, worker = self.vm, self.worker
        require(not self.entered and u64(vm, self.page+16) == 0, 'confirmation déjà fournie')
        require(vm.mem_read(self.page, 12) == struct.pack('<3I', 0xf9000800, 0xd503205f, 0x17ffffff),
                'entrée secondaire libérée ou modifiée')
        primary = vm.context_save()
        try:
            vm.context_restore(self.accepted)
            vm.ctl_flush_tb()
            worker.until(HOST+smp.INVOKE, self.page+4)
            require(worker.entries == [p.ENTER_SECONDARY, ENTER, ERET], 'entrée CPU 11')
            require(vm.reg_read(PS) & 31 == 5 and u64(vm, self.page+16) == self.page,
                    'confirmation EL1h absente')
            self.entered = True
        finally:
            vm.context_restore(primary)
            vm.ctl_flush_tb()

    def advance(self):
        super().advance()
        vm, worker = self.vm, self.worker
        if self.event == 'mailbox':
            if self.bounded:
                phase, packet = recovery.signal(vm, SLOT, None)
                if phase == 4:
                    self.event = None
                    return
                worker.messages.append((SLOT, *packet))
            else:
                worker.transport(vm, HOST+self.signal, 4, None)
            if len(worker.messages) == 1:
                worker.check_waiting()
                worker.receive_init(self.fresh)
                self.secondary = worker.initialize_secondary()
            else:
                self.accepted = worker.receive_launch(self.secondary)
        elif self.event == 'resume':
            self.resume_secondary()
        self.event = None

    def run(self, entry):
        super().run(entry)
        expected = [(p.VERSION, 0, 0, 0, 0x10001), (p.FEATURES, p.ON64, 0, 0, 0),
                    (p.FEATURES, p.INFO64, 0, 0, 0), (p.FEATURES, 0xc4000023, 0, 0, -1)]
        expected.extend((p.INFO64, affinity, 0, 0, int(i != 0))
                        for i, affinity in enumerate(self.stage.affinities))
        expected.append((p.INFO64, 0x10204, 0, 0, -2))
        if self.bounded:
            expected.extend(self.failures.verify(self.vm, self.page))
        expected.append((p.ON64, TARGET, self.page, self.page, 0))
        states = [2]*4 if self.stalled else [2, 2, 0]
        expected.extend((p.INFO64, TARGET, 0, 0, state) for state in states)
        require(not self.path and self.calls == expected, 'réponses PSCI incorrectes')
        require(len(self.worker.messages) == 2 and self.entered != self.stalled, 'cycle CPU_ON')
        require(self.vm.mem_read(CORE_DATA+32*CPU, 4) == struct.pack('<I', states[-1]), 'état PSCI')
        require(u64(self.vm, self.page+16) == (0 if self.stalled else self.page), 'page réservée')
        marker = b'OB_PSCI_PENDING' if self.stalled else b'OB_PSCI_READY'
        require(self.tx.count(b'OB_PSCI_') == 1 and marker+b'\r\n' in self.tx, 'verdict PSCI absent')
        response = self.tx.split(marker, 1)[1]
        require(b'Shell>' in response and (b'start failed: Time out' in response) == self.stalled,
                'statut de retour de la sonde EFI')
        if self.stalled:
            # Le shell est revenu. Une arrivée tardive ne doit pas viser l'application déchargée.
            self.resume_secondary()
            require(self.vm.mem_read(CORE_DATA+32*CPU, 4) == bytes(4), 'confirmation tardive absente')
        print(len(expected), 'SMC depuis Mu, CPU 11,', marker.decode())


if __name__ == '__main__':
    stalled = '--stalled' in sys.argv
    if stalled:
        sys.argv.remove('--stalled')
    bounded = '--recovery' in sys.argv
    if bounded:
        sys.argv.remove('--recovery')
    main(stage2=Recovered if bounded else Firmware,
         probe_args=('--recovery' if bounded else '--psci',),
         console_factory=lambda *args: Client(*args, stalled))
