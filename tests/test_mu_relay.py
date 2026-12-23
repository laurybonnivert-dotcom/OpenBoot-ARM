"""SPI synthétique via deux machines ARM64 et une interface CPU GICv2 simulée."""
import hashlib
from pathlib import Path
import runpy
import signal
import subprocess
import sys

from aic_controller import Controller, SPI
from mu_boot import GIC36, PASS, arm, machine, require, uni
from mu_console import Console, FD_UART, IAR, PC, PS, STARTUP

READY = b'OB_IRQ_READY\r\n'
OK = b'OB_IRQ_OK\r\n'


class RelayConsole(Console):
    def __init__(self, vm, controller, deliver):
        self.controller = controller
        self.fired = False
        self.transfers = []
        self.deliver = deliver
        self.enables = []
        super().__init__(vm)
        enable = GIC36[0]+0x100+4*(SPI//32)
        for reg in (enable, enable+0x80):
            vm.hook_add(uni.UC_HOOK_MEM_WRITE, self.enable, enable, begin=reg, end=reg)

    def enable(self, vm, access, addr, size, value, enable):
        if PASS in self.tx and value & (1 << (SPI % 32)):
            require(size == 4, 'largeur GICD')
            self.enables.append(addr == enable)

    def accept(self, *args):
        if not self.fired:
            super().accept(*args)

    def finish(self, *args):
        if not self.fired:
            super().finish(*args)

    def cpu_read(self, vm, offset, size, user):
        if offset == 12:
            require(size == 4 and not self.transfers and self.controller.vi, 'IAR inattendu')
            value = self.controller.iar()
            self.transfers.append(('IAR', value))
            require(value == SPI and not self.controller.vi, 'SPI ou VI incorrect')
            return value
        return int.from_bytes(self.page[offset:offset+size], 'little')

    def cpu_write(self, vm, offset, size, value, user):
        if offset == 16:
            require(size == 4 and value == SPI and self.transfers == [('IAR', SPI)],
                    'EOIR hors séquence')
            require(self.controller.masks == [True], 'démasquage avant EOIR')
            self.controller.eoi(value)
            self.transfers.append(('EOIR', value))
        else:
            self.page[offset:offset+size] = value.to_bytes(size, 'little')

    def advance(self):
        vm = self.vm
        state = vm.reg_read(PS)
        if (not self.deliver or self.fired or self.enables != [True] or
                state & 0x80 or self.sent != self.eoi):
            return super().advance()
        require(not self.pending and (state & 15) == 5, 'CPU invité indisponible')
        self.fired = True
        base = IAR - 12
        self.page = vm.mem_read(base, 4096)
        vm.mem_unmap(base, 4096)
        vm.mmio_map(base, 4096, self.cpu_read, None, self.cpu_write, None)
        require(self.controller.bind(), 'liaison AIC refusée')
        self.controller.event()
        require(self.controller.vi and self.controller.masks == [True], 'VI absente')
        # Unicorn ne câble pas la sortie VI à l'autre CPU. Entrée architecturale
        # seulement, aucun appel direct au gestionnaire EFI ni valeur IAR imposée.
        vector = vm.reg_read(arm.UC_ARM64_REG_VBAR_EL1)
        require(vector, 'VBAR absent')
        vm.cpr_write(3, 0, 4, 0, 0, state)
        vm.reg_write(arm.UC_ARM64_REG_ELR_EL1, vm.reg_read(PC))
        vm.reg_write(PS, state | 0x3c0)
        vm.emu_start(vector+0x280, 0, count=100000)


def main(ref, mu, firmware):
    fd = firmware.read_bytes()
    require(hashlib.sha256(fd).hexdigest() == FD_UART, 'FD inconnu')
    app = Path(subprocess.check_output(['sh', 'scripts/mu_probe.sh', mu, '--irq'],
                                       text=True).strip())
    disk = runpy.run_path('scripts/qemu-acpi.py')['media'](app.read_bytes(), STARTUP)
    for deliver in (True, False):
        signal.alarm(60)
        trial(ref, fd, disk, deliver)
        signal.alarm(0)


def trial(ref, fd, disk, deliver):
    ctrl = Controller(ref)
    console = RelayConsole(machine(fd, disk, True), ctrl, deliver)
    console.run()
    require(console.enables == [True, False], 'activation ou retrait du SPI absent')
    # Isoler le verdict de la sonde des messages des pilotes au démarrage.
    result = console.tx.split(PASS, 1)[1]
    if not deliver:
        require(console.tx.count(READY) == 1 and OK not in console.tx and
                result.count(b'start failed: Time out') == 1 and
                not console.transfers and not ctrl.masks, 'faux succès sans IRQ')
        print('Mu sans IRQ, aucun gestionnaire exécuté et shell rétabli')
        return
    require(b'start failed:' not in result, 'retour EFI en erreur')
    require(console.tx.count(READY) == console.tx.count(OK) == 1, 'sonde IRQ incomplète')
    require(console.transfers == [('IAR', SPI), ('EOIR', SPI)], 'ordre IRQ incorrect')
    require(ctrl.masks == [True, False] and not ctrl.vi and not any(ctrl.lrs),
            'fin IRQ incomplète')
    print('Mu et m1n1, SPI 89 traité une fois, source réarmée et shell rétabli')


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
