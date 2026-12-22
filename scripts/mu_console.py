"""Essai ConIn du profil Mu UART sous Unicorn. Aucun périphérique hôte."""
import argparse
import hashlib
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile

from mu_boot import BASE, FAIL, PASS, UART, arm, machine, require, uni

FD_UART = '9862cf32d404aa175bd7376459f733cbd90d2a58c45c83edeff815ab8e833561'
STARTUP = b'@echo -off\r\n'
COMMAND = b'fs2:\\EFI\\BOOT\\OBPROBE.EFI'
IAR, EOIR, TIMER = 0xf3000000c, 0xf30000010, 17
PC, PS = arm.UC_ARM64_REG_PC, arm.UC_ARM64_REG_PSTATE
PROMPT = b'Shell>'


class Console:
    def __init__(self, vm):
        self.vm = vm
        self.tx = bytearray()
        self.pending = bytearray()
        self.consumed = bytearray()
        self.sent = self.ack = self.eoi = 0
        vm.hook_add(uni.UC_HOOK_MEM_WRITE, self.write, begin=UART+32, end=UART+32)
        vm.hook_add(uni.UC_HOOK_MEM_READ, self.read, begin=UART+36, end=UART+36)
        vm.hook_add(uni.UC_HOOK_MEM_READ, self.accept, begin=IAR, end=IAR)
        vm.hook_add(uni.UC_HOOK_MEM_WRITE, self.finish, begin=EOIR, end=EOIR)

    def write(self, vm, access, addr, size, value, user):
        # Le hook précède le stockage. À la reprise, enregistrer cet octet une seule fois.
        if not self.pending and not self.sent and self.tx.endswith(PROMPT):
            vm.emu_stop()
            return
        self.tx.append(value & 255)
        require(len(self.tx) <= 1024*1024, 'trace série trop longue')

    def read(self, vm, access, addr, size, value, user):
        require(size == 4 and self.pending, 'lecture UART à vide ou de largeur inattendue')
        byte = self.pending.pop(0)
        self.consumed.append(byte)
        vm.mem_write(addr, struct.pack('<I', byte))
        if not self.pending:
            vm.mem_write(UART+16, b'\x06')

    def queue(self, data):
        require(data and not self.pending, 'file UART déjà occupée ou entrée vide')
        self.pending.extend(data)
        self.vm.mem_write(UART+16, b'\x07')

    def accept(self, vm, access, addr, size, value, user):
        if self.sent:
            require(self.ack+1 == self.sent and self.ack == self.eoi, 'lecture IAR inattendue')
            self.ack += 1

    def finish(self, vm, access, addr, size, value, user):
        if self.sent:
            require(value == TIMER and self.eoi+1 == self.ack, 'EOIR inattendu')
            self.eoi += 1

    def advance(self):
        vm = self.vm
        state = vm.reg_read(PS)
        resume = vm.reg_read(PC)
        if not self.pending or state & 0x80 or self.sent != self.eoi:
            vm.emu_start(resume, 0, count=100000)
            return
        vector = vm.reg_read(arm.UC_ARM64_REG_VBAR_EL1)
        require(vector and (state & 15) == 5, 'vecteur IRQ EL1h indisponible')
        # Le modèle Unicorn ne fait pas expirer le temporisateur physique.
        # Produire l'exception, puis laisser le code invité traiter l'IRQ et exécuter ERET.
        vm.cpr_write(3, 3, 14, 2, 1, 5)  # CNTP_CTL_EL0, ENABLE et ISTATUS
        vm.cpr_write(3, 3, 14, 2, 2, max(0, vm.cpr_read(3, 3, 14, 0, 1)-1))
        vm.mem_write(IAR, struct.pack('<I', TIMER))
        vm.cpr_write(3, 0, 4, 0, 0, state)  # SPSR_EL1
        vm.reg_write(arm.UC_ARM64_REG_ELR_EL1, resume)
        vm.reg_write(PS, state | 0x3c0)
        self.sent += 1
        vm.emu_start(vector+0x280, 0, count=100000)

    def wait(self, condition, message, limit=200):
        for _ in range(limit):
            require(FAIL not in self.tx, 'sonde ACPI en échec')
            if condition() and self.sent == self.eoi:
                return
            self.advance()
        raise ValueError(message)

    def run(self, entry=BASE):
        # Le shell gère son propre compte à rebours. Ne livrer les IRQ
        # simulées que pour la saisie après apparition de l’invite.
        self.vm.emu_start(entry, 0, timeout=30000000)
        require(self.tx.endswith(PROMPT), 'invite série absente')
        # Recompiler les blocs avec le compteur d’instructions actif à la reprise.
        # Les délais courts en temps réel peuvent bloquer Unicorn pendant une IRQ.
        self.vm.ctl_flush_tb()
        require(b'[Bds]Booting Internal UEFI Shell' in self.tx, 'shell UEFI non chargé')
        require(b'Connect ConIn failed' not in self.tx, 'échec ConIn signalé par BDS')
        require(PASS not in self.tx and not self.consumed, 'exécution prématurée')
        start = len(self.tx)
        self.queue(COMMAND)
        self.wait(lambda: not self.pending, 'commande non lue')
        self.wait(lambda: COMMAND in self.tx[start:], 'écho incomplet')
        require(b'OBPROBE.EFI' not in self.tx[:start] and self.tx[start:].count(b'OBPROBE.EFI') == 1,
                'ouverture prématurée de la sonde')
        require(PASS not in self.tx and FAIL not in self.tx, 'sonde lancée avant Entrée')
        enter = len(self.tx)
        self.queue(b'\r')
        self.wait(lambda: not self.pending and PASS+b'\r\n' in self.tx, 'sonde sans réponse')
        self.wait(lambda: PROMPT in self.tx.split(PASS, 1)[1], 'invite non rétablie')
        opened = b"FSOpen: Open '" + COMMAND[4:] + b"' Success"
        require(opened in self.tx[enter:self.tx.index(PASS)], 'chargement EFI absent')
        require(self.consumed == COMMAND+b'\r', 'octets UART incorrects')
        require(self.sent == self.ack == self.eoi > 0, 'IRQ incomplètes')
        require(self.tx.count(PASS) == 1 and FAIL not in self.tx, 'verdict non unique')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mu', type=Path)
    parser.add_argument('fd', type=Path)
    args = parser.parse_args()
    fd = args.fd.read_bytes()
    require(hashlib.sha256(fd).hexdigest() == FD_UART, 'FD UART inconnu')
    app = Path(subprocess.check_output(['sh', 'scripts/mu_probe.sh', args.mu], text=True).strip())
    disk = runpy.run_path('scripts/qemu-acpi.py')['media'](app.read_bytes(), STARTUP)
    log = Path(tempfile.mkdtemp(dir='build', prefix='mu-console.'))/'serial.log'
    console = Console(machine(fd, disk, True))
    try:
        console.run()
    finally:
        log.write_bytes(console.tx)
        print(log, 'RX', len(console.consumed), 'IRQ/IAR/EOIR', console.sent, console.ack, console.eoi)
    print('ConIn UART, commande, sonde ACPI et retour au shell validés')


if __name__ == '__main__':
    main()
