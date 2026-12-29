"""Observer l’entrée du chargeur ARM64 du média WinPE depuis Mu."""
import argparse
import hashlib
from pathlib import Path
import re
import signal
import sys

import test_psci_gic as smp
import test_hv_icc as icc
import test_hv_timer as timer
from mu_boot import FB, RAM, RAM_BOOT_SIZE, UART, arm, map_ram, require, uni
from mu_console import PC, PS, PROMPT
from mu_handoff import HOST, main
from mu_media import BOOT, WIM, entry_point, esp, fat32, winpe
from mu_start import X0
from mu_stage2 import BACKING, LOW, LOW_TAIL, LENGTH
from test_psci_timer import run_bounded


class Loader(smp.Platform):
    trace_prefix = 'mu-bootaa64.'
    all_on = False
    expected_frames = [0]  # Seul le pilote de Mu intervient avant le chargeur.

    def trace(self, vm, pc, size, user):
        # Le chargeur lit aussi ID_AA64ISAR0_EL1. Le compter hors des paires IAR/EOI.
        if (pc == HOST+timer.SYNC and vm.cpr_read(*icc.ESR) >> 26 == 0x18
                and icc.decode(vm) == ((0, 6, 0), 1)):
            self.isar_reads += 1
            return
        super().trace(vm, pc, size, user)

    def verify_guest(self):
        super().verify_guest()
        print('Lectures ISAR0', self.isar_reads, 'échéances CNTP', len(self.deadlines))

    def build(self):
        self.isar_reads = 0
        super().build()
        # La fenêtre basse accueille BOOTAA64, puis les images de Windows PE.
        map_ram(self.vm, BACKING, LOW_TAIL-BACKING)
        # Compléter la banque que platform_vm alloue partiellement avant la vidéo.
        start = RAM+RAM_BOOT_SIZE
        map_ram(self.vm, start, FB-start)


class Trace:
    sent = 0
    consumed = b''

    def __init__(self, stage, boot, flat):
        self.flat = flat
        self.opened = set()
        self.media_checked = False
        self.stage = stage
        self.vm = stage.vm
        self.rva, self.code = entry_point(boot)
        self.tx = bytearray()
        self.target = self.entered = None
        self.vm.hook_add(uni.UC_HOOK_MEM_UNMAPPED, self.fault)
        self.vm.hook_add(uni.UC_HOOK_MEM_WRITE, self.write, begin=UART+32, end=UART+32)

    def fault(self, vm, access, addr, size, value, user):
        print(f'Accès {access} à {addr:#x} sur {size} octets, PC {vm.reg_read(PC):#x}')
        return False

    def write(self, vm, access, addr, size, value, user):
        self.tx.append(value & 255)
        require(len(self.tx) <= 1024*1024, 'trace excessive')
        if self.tx.endswith(PROMPT):
            vm.emu_stop()
        if value != 10:
            return
        if self.entered:
            line = bytes(self.tx[-160:]).splitlines()[-1]
            for name in (b'BCD', b'boot.wim', b'boot.sdi'):
                if line == b"FSOpen: Open '"+name+b"' Success":
                    self.opened.add(name)
                    print(line.decode(), flush=True)
            if len(self.opened) == 3 and not self.media_checked:
                self.media_checked = True
                vm.emu_stop()
            return
        if self.target or b'can be loaded after EndOfDxe: VirtualDisk' not in self.tx[-2048:]:
            return
        line = bytes(self.tx[-160:]).splitlines()[-1]
        match = re.search(rb'Loading driver at 0x([0-9A-Fa-f]+) EntryPoint=0x([0-9A-Fa-f]+)', line)
        if not match:
            return
        require(b"FSOpen: Open '\\EFI\\BOOT\\BOOTAA64.EFI' Success" in self.tx,
                'ouverture du chargeur absente')
        device = bytes(self.tx[-2048:]).rsplit(b'can be loaded after EndOfDxe: VirtualDisk', 1)[1].splitlines()[0]
        require(device.endswith(b'\\EFI\\BOOT\\BOOTAA64.EFI.') and
                ((b'/HD(1,GPT,' in device) == (not self.flat)), 'chemin EFI inattendu')
        base, self.target = (int(s, 16) for s in match.groups())
        require(LOW <= base < LOW+LENGTH and self.target == base+self.rva, 'point d’entrée du mauvais exécutable')
        print(f'Image chargée à {base:#x}, entrée {self.target:#x}', flush=True)
        self.entry_hook = vm.hook_add(uni.UC_HOOK_CODE, self.arrive, begin=self.target, end=self.target+4)

    def arrive(self, vm, pc, size, user):
        if pc == self.target+4:
            require(self.entered == self.target, 'instruction initiale non observée')
            vm.emu_stop()
            return
        require(vm.reg_read(PS) & 31 == 5 and size == 4 and vm.mem_read(BACKING+pc-LOW, 4) == self.code,
                'code ou niveau de privilège inattendu')
        table = vm.reg_read(X0+1)
        if LOW <= table < LOW+LENGTH:
            table += BACKING-LOW
        require(vm.reg_read(X0) and vm.mem_read(table, 8) == b'IBI SYST', 'arguments EFI')
        self.table = table
        self.entered = pc
        self.lr = vm.reg_read(arm.UC_ARM64_REG_LR)

    def run(self, entry):
        run_bounded(self.vm, entry, 100)
        require(self.entered and self.vm.reg_read(PC) == self.entered+4, 'arrêt hors entrée EFI')
        require(self.entered == self.target, 'entrée BOOTAA64.EFI non atteinte')
        self.vm.hook_del(self.entry_hook)
        self.vm.ctl_flush_tb()
        print('Point d’entrée BOOTAA64.EFI atteint en EL1h, première instruction exécutée')

        status = []

        def returned(vm, pc, size, user):
            status.append(vm.reg_read(X0))
            print(f'Retour du chargeur {status[-1]:#018x}', flush=True)
            vm.emu_stop()

        vm = self.vm
        vm.hook_add(uni.UC_HOOK_CODE, returned, begin=self.lr, end=self.lr)
        timer.TICKS(vm._uch, 3000)
        try:
            run_bounded(vm, vm.reg_read(PC), 45)
        finally:
            print(f'Arrêt après entrée à {vm.reg_read(PC):#x}', flush=True)
        if self.flat:
            require(status == [0x8000000000000002] and not self.opened, 'témoin FAT32 inattendu')
            print('Témoin FAT32 direct, refus EFI_INVALID_PARAMETER reproduit')
        else:
            require(not status and len(self.opened) == 3, 'ouverture BCD, WIM ou SDI absente')


# Profil de contrôle de l’ADK épinglé. Aucune instruction de Windows dans le dépôt.
WIM_HASH = '673bfc827157c76000abedc7ccdc39489cc85d66fe0931a871efe52279bb346e'
WINLOAD_HASH = '07527c4f1744586868a42e98a5da0c03347edd5192260bffdf93d8fbdde9323a'
KERNEL_HASH = '8248effa41755a8593ee71abac63c952f68a1b3176870fc91d8a34184f99cf88'


def physical(ipa):
    return ipa+BACKING-LOW if LOW <= ipa < LOW+LENGTH else ipa


def pointer(vm, ipa):
    return int.from_bytes(vm.mem_read(physical(ipa), 8), 'little')


def kernel_ipa(vm, pc):
    # TTBR1_EL1, 47 bits, pages de 4 Kio, premier niveau de 256 entrées.
    tcr = vm.cpr_read(3, 0, 2, 0, 2)
    require((tcr >> 16) & 63 == 17 and (tcr >> 30) & 3 == 2, 'géométrie TTBR1 inconnue')
    mask = (1 << 48)-1
    table = vm.cpr_read(3, 0, 2, 0, 1) & mask & -2048
    for shift in (39, 30, 21, 12):
        index = (pc >> shift) & (255 if shift == 39 else 511)
        desc = pointer(vm, table+8*index)
        kind = desc & 3
        if (shift in (30, 21) and kind == 1) or (shift == 12 and kind == 3):
            offset = (1 << shift)-1
            return (desc & mask & ~offset) | (pc & offset)
        require(kind == 3, 'descripteur TTBR1 invalide')
        table = desc & mask & -4096
    raise ValueError('traduction TTBR1 absente')


def kernel_entry(console):
    vm = console.vm
    # EFI_SYSTEM_TABLE.BootServices puis EFI_BOOT_SERVICES.ExitBootServices.
    service = pointer(vm, pointer(vm, console.table+96)+24+26*8)
    stages = []
    observer = []
    winload = 0xd77000+0x74c8

    def loader(cpu, pc, size, user):
        code = cpu.mem_read(physical(pc), 64)
        require(hashlib.sha256(code).hexdigest() == WINLOAD_HASH, 'entrée winload inconnue')
        stages.append('winload')
        print(f'Entrée winload.efi vérifiée à {pc:#x}', flush=True)

    def kernel(cpu, pc, size, user):
        ipa = kernel_ipa(cpu, pc)
        code = cpu.mem_read(physical(ipa), 64)
        require(pc & 4095 == 0x7a0 and hashlib.sha256(code).hexdigest() == KERNEL_HASH,
                'premier bloc haut différent de l’entrée de ntoskrnl.exe')
        stages.append('ntoskrnl')
        print(f'Entrée ntoskrnl.exe vérifiée à {pc:#x}, IPA {ipa:#x}', flush=True)
        cpu.emu_stop()

    def returned(cpu, pc, size, user):
        status = cpu.reg_read(X0)
        print(f'ExitBootServices a renvoyé {status:#x}', flush=True)
        require(status == 0, 'échec ExitBootServices')
        stages.append('exit')
        observer.append(cpu.hook_add(uni.UC_HOOK_BLOCK, kernel,
                                     begin=0xffff000000000000, end=0xffffffffffffffff))

    def exiting(cpu, pc, size, user):
        lr = cpu.reg_read(arm.UC_ARM64_REG_LR)
        require(0xd77000 <= lr < 0xd77000+0x30e000, 'appelant hors winload')
        cpu.hook_add(uni.UC_HOOK_CODE, returned, begin=lr, end=lr)

    vm.hook_add(uni.UC_HOOK_CODE, loader, begin=winload, end=winload)
    vm.hook_add(uni.UC_HOOK_CODE, exiting, begin=service, end=service)
    try:
        run_bounded(vm, vm.reg_read(PC), 150)
    finally:
        for hook in observer:
            vm.hook_del(hook)
        vm.ctl_flush_tb()
    require(stages == ['winload', 'exit', 'ntoskrnl'], f'transfert incomplet {stages}')


def run(folder, flat=False, kernel=False, loader=Loader, *, keys=False, interactive=False, shared=None):
    files = winpe(folder)
    if kernel or flat:
        require(hashlib.sha256(files[WIM]).hexdigest() == WIM_HASH, 'WIM hors profil épinglé')
    if keys or interactive:
        require(kernel and not flat, 'la sonde exige le profil NT sur GPT')
        from winpe_keys import with_keys
        files[WIM] = with_keys(files[WIM], WIM_HASH, interactive=interactive)
    boot = files[BOOT]
    print('BOOTAA64.EFI', len(boot), hashlib.sha256(boot).hexdigest(), flush=True)

    def media():
        disk = fat32(files)
        files.clear()
        return disk if flat else esp(disk)

    console = main(stage2=loader, media_factory=media, shared=shared,
                   console_factory=lambda stage, ref, image: Trace(stage, boot, flat))
    if kernel:
        kernel_entry(console)
    return console


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, usage='%(prog)s [options] Media ref mu fd acpi')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--flat', action='store_true', help='témoin négatif FAT32 direct sans GPT')
    mode.add_argument('--kernel', action='store_true', help='vérifier le transfert au noyau du WIM épinglé')
    parser.add_argument('media', type=Path)
    options, sys.argv[1:] = parser.parse_known_args()
    signal.alarm(310)
    run(options.media, options.flat, options.kernel)
    signal.alarm(0)
