"""Passage EL2 → EL1h de m1n1 vers Mu, en RAM dans Unicorn, profil assisté."""
import argparse
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import runpy
import struct
import subprocess
import tempfile

from mu_high import FD_UART42, relocate_lab, verify_native
from mu_layout import site
from mu_boot import (ADT, ARGS, BASE, END, FB, RAM, adt, arm, check_stacks, live_tables,
                     map_ram, platform_vm, require, resources, tables, uni)
from mu_console import Console, FD_UART, PS, STARTUP

# Offsets de m1n1.bin du banc T6040, liés à son empreinte dans audit/t6040-lab.sha256.
HOST = 0x1000000
RELA, RELA_START, RELA_END = 0x59b4c, 0x8ba70, 0x90f90
COMPUTE, CALL, ENTER, ERET = 0x43380, 0x187f0, 0x7904, 0x7960
QUARANTINE, PARK, SAVED_SP, STACK = site(0x109458), 0x1b5ec, site(0x109f50), 0xbe4000
STOP, RESULT, REGS = HOST+0xe00000, HOST+0xe01000, HOST+0xe02000
VIRT = 0xfffffe0010000000 + (RAM & (0x2000000-1))

# Tailles du test hv_assisted_layout_test.c. Les espaces réservés au
# TrustCache, à SEPFW et à preoslog restent vides dans cette machine.
SIZES = (0x5c000, 0x58000, 0x1d88000, 0x56c000, 0x40000)
EXPECTED = (ADT, 0x85105c000, BASE, 0x852e3c000, 0x8533a8000, ARGS, ARGS+0x4000)


@dataclass(frozen=True)
class Profile:
    manifest: str
    begin: int
    end: int
    relocate: int
    compute: int
    snapshot: int
    alloc: int
    debug: int
    kick: int


LAB = Profile('audit/t6040-lab.sha256', RELA_START, RELA_END, RELA, COMPUTE,
              0x63578, 0x6a824, 0x5f5e0, 0x460ac)


def load_host(ref, profile=LAB):
    image = (ref/'m1n1_windows/build/m1n1.bin').read_bytes()
    rows = Path(profile.manifest).read_text().splitlines()
    pins = {name: digest for digest, name in (line.split() for line in rows)}
    require(hashlib.sha256(image).hexdigest() == pins['m1n1.bin'], 'm1n1 inconnu')
    return image


def call(vm, offset, *args, limit=100000):
    for i, value in enumerate(args):
        vm.reg_write(arm.UC_ARM64_REG_X0+i, value)
    vm.reg_write(arm.UC_ARM64_REG_LR, STOP)
    vm.emu_start(HOST+offset, STOP, count=limit)
    require(vm.reg_read(arm.UC_ARM64_REG_PC) == STOP, 'retour m1n1 absent')
    return vm.reg_read(arm.UC_ARM64_REG_X0)


def relocate(vm, image, profile=LAB):
    map_ram(vm, HOST, 0x1000000)
    vm.mem_write(HOST, image)
    vm.reg_write(PS, 0x3c9)  # EL2h, DAIF masqué
    # Une écriture système après PSTATE actualise le niveau de traduction d’Unicorn.
    vm.cpr_write(3, 4, 1, 1, 0, 1 << 31)  # HCR_EL2.RW, VM=0
    vm.cpr_write(3, 4, 13, 0, 2, 0)  # TPIDR_EL2, processeur de démarrage
    vm.reg_write(arm.UC_ARM64_REG_SP, HOST+STACK)
    call(vm, profile.relocate, HOST, HOST+profile.begin, HOST+profile.end)
    require(vm.mem_read(HOST+0x7998, 8) == struct.pack('<Q', HOST+SAVED_SP), 'relocation hv_saved_sp')


def layout(vm, sizes, profile=LAB):
    require(call(vm, profile.compute, RAM, *sizes, RESULT) == 1, 'débordement m1n1')
    actual = struct.unpack('<7Q', vm.mem_read(RESULT, 56))
    require(actual == EXPECTED, 'plan incompatible avec Mu')
    return actual


def prepare(vm, fd, *, full_start=False, profile=LAB, native42=False):
    require(hashlib.sha256(fd).hexdigest() == (FD_UART42 if native42 else FD_UART), 'FD UART inconnu')
    # Propriété synthétique pour reproduire exactement la taille ADT du cas amont.
    pad = SIZES[0] - len(adt(True, chosen=[('lab-padding', b'')]))
    tree = adt(True, chosen=[('lab-padding', bytes(pad))])
    tree_pa, _, entry, _, _, args, top = layout(vm, (len(tree), SIZES[1], len(fd), *SIZES[3:]), profile)
    boot = bytearray(0x480)  # struct boot_args rv3 de xnuboot.h
    struct.pack_into('<HH4x10QI4xQI', boot, 0, 3, 2, VIRT, RAM, END-RAM, top,
                     FB, 1, 10240, 2560, 1600, 32, 0, VIRT+tree_pa-RAM, len(tree))
    struct.pack_into('<Q', boot, 0x478, END-RAM)
    vm.mem_write(tree_pa, tree)
    vm.mem_write(entry, fd)
    vm.mem_write(args, bytes(boot))
    # Arguments en mémoire du client assisté.
    vm.mem_write(REGS, struct.pack('<4Q', args, 0, 0, 0))
    if not full_start:
        vm.reg_write(arm.UC_ARM64_REG_X21, entry)
        vm.reg_write(arm.UC_ARM64_REG_X22, REGS)
    for i in range(5):
        vm.reg_write(arm.UC_ARM64_REG_X0+i, 0xdead0000+i)
    vm.ctl_flush_tb()


def check_entry(vm, frame=0):
    regs = tuple(vm.reg_read(arm.UC_ARM64_REG_X0+i) for i in range(5))
    require(regs == (ARGS, 0, 0, 0, BASE), 'arguments X0-X4')
    require(vm.reg_read(PS) & 0x3df == 0x3c5, 'EL1h ou DAIF')
    require(vm.reg_read(arm.UC_ARM64_REG_SP) == 0, 'pile invitée')
    saved = struct.unpack('<Q', vm.mem_read(HOST+SAVED_SP, 8))[0]
    require(saved == HOST+STACK-frame-0x70, 'pile EL2 non sauvegardée')
    virt, phys, size, top = struct.unpack('<4Q', vm.mem_read(ARGS+8, 32))
    ptr, length = struct.unpack('<QI', vm.mem_read(ARGS+96, 12))
    require((virt, phys, size, top) == (VIRT, RAM, END-RAM, ARGS+0x4000), 'mémoire invitée')
    require(ptr-virt+phys == ADT and length == SIZES[0], 'adresse virtuelle ADT')
    require(vm.cpr_read(3, 0, 1, 0, 0) & 1 == 0, 'MMU déjà active')


def launch(vm, console, *, start=CALL, frame=0):
    # Observer les trois points sans réécrire PC ni les arguments après le BL.
    seen = []

    def observe(cpu, address, size, user):
        if getattr(console, "secondary_slot", None) == cpu.cpr_read(3, 4, 13, 0, 2):
            # La sonde PSCI surveille séparément le passage du secondaire.
            require(address != BASE, 'retour du secondaire au début de Mu')
            return
        if address == BASE:
            check_entry(cpu, frame)
        else:
            require(cpu.reg_read(PS) & 15 == 9, 'départ hors EL2h')
        if address == HOST+ERET:
            require(cpu.cpr_read(3, 4, 4, 0, 1) == BASE, 'ELR_EL2')
            require(cpu.cpr_read(3, 4, 4, 0, 0) == 0x3c5, 'SPSR_EL2')
        seen.append(address)

    route = [HOST+ENTER, HOST+ERET, BASE]
    hooks = [vm.hook_add(uni.UC_HOOK_CODE, observe, begin=a, end=a) for a in route]
    try:
        console.run(entry=HOST+start)
        require(seen == route, 'chemin hv_enter_guest → ERET → Mu')
    finally:
        for hook in hooks:
            vm.hook_del(hook)


def main(*, stage2=None, probe_args=(), console_factory=None, shared=None, startup=STARTUP,
         media_factory=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('ref', 'mu', 'fd', 'acpi'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    require(not console_factory or stage2, 'console PSCI sans traduction EL2')
    profile = getattr(stage2, 'profile', LAB)
    image = load_host(args.ref, profile)
    fd = args.fd.read_bytes()
    high = getattr(stage2, 'high', False)
    native42 = high and hashlib.sha256(fd).hexdigest() == FD_UART42
    if media_factory:
        require(native42, 'le test du média exige le FD UART natif 42 bits')
        disk = media_factory()
    else:
        app = Path(subprocess.check_output(['sh', 'scripts/mu_probe.sh', args.mu, *probe_args],
                                           text=True).strip())
        disk = runpy.run_path('scripts/qemu-acpi.py')['media'](app.read_bytes(), startup)
    vm = platform_vm(disk, True, shared=shared, model=getattr(stage2, 'cpu_model', arm.UC_CPU_ARM64_A57))
    del disk
    relocate(vm, image, profile)
    if stage2:
        translation = stage2(vm)
        translation.build()
    start = getattr(stage2, 'start', CALL)
    prepare(vm, fd, full_start=start != CALL, profile=profile, native42=native42)
    if native42:
        require(hasattr(translation, 'use_native42'), 'profil sans sites natifs 42 bits')
        verify_native(vm, fd, args.acpi)
        translation.use_native42()
    elif high:
        relocate_lab(vm, args.acpi, SIZES[2])
    if stage2:
        translation.activate_guest()
    console = console_factory(translation, args.ref, image) if console_factory else Console(vm)
    prefix = getattr(stage2, 'trace_prefix', 'stage2.') if stage2 else 'handoff.'
    log = Path(tempfile.mkdtemp(dir='build', prefix=prefix))/'serial.log'
    try:
        launch(vm, console, start=start, frame=getattr(stage2, 'frame', 0))
    finally:
        log.write_bytes(console.tx)
        print(log, 'RX', len(console.consumed), 'IRQ', console.sent, flush=True)
    require(vm.cpr_read(3, 0, 1, 0, 0) & 1, 'MMU inactive après Mu')

    def pointer(prefix):
        found = re.findall(prefix+rb'0x([0-9A-Fa-f]+)', console.tx)
        require(len(found) == 1, 'adresse DXE absente ou répétée')
        return int(found[0], 16)

    rsdp = pointer(b'ACPI LIVE: RSDP @ ')
    hob = pointer(b'HOBLIST address in DXE = ')
    expected = tables(args.acpi, True, high=high)
    sizes = live_tables(vm.mem_read, rsdp, expected, True)
    if stage2 and hasattr(translation, 'configure_acpi'):
        expected = translation.configure_acpi(rsdp, expected)
        sizes = live_tables(vm.mem_read, rsdp, expected, True)
    print('ACPI', sizes)
    print('HOB', check_stacks(resources(vm.mem_read, hob), True))
    if stage2:
        translation.verify_guest()
    if media_factory:
        print('m1n1 EL2h → ERET → Mu EL1h → entrée EFI vérifiée')
    elif getattr(console, 'stalled_in_guest', False):
        print('m1n1 EL2h → Mu EL1h → shell → charge interrompue par le banc')
    else:
        print('m1n1 EL2h → ERET → Mu EL1h → shell → sonde ACPI → shell OK')
    return console


if __name__ == '__main__':
    main()
