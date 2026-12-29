"""Régression PSCI à deux moteurs, code invité synthétique, sans média Windows."""
import hashlib
from pathlib import Path
import signal
import struct
import sys
import time

from test_winpe_init import Kernel
from winpe_smp import Memory, with_secondary, entry_address, RETURN
from mu_boot import BASE, platform_vm, require, uni
from mu_console import PC, PS
from mu_handoff import FD_UART42, HOST, load_host, prepare, relocate
from mu_start import START, X0
from mu_sync import u64
from test_mu_psci import ON64


def probe(ref, fd, mode):
    from mu_layout import WINPE_USB
    from winpe_usb import with_usb
    cls = with_secondary(with_usb(Kernel) if WINPE_USB else Kernel, ref)
    vm = platform_vm(bytes(4096), True, model=cls.cpu_model, shared=Memory())
    relocate(vm, load_host(ref, cls.profile), cls.profile)
    stage = cls(vm)
    stage.build()
    image = fd.read_bytes()
    require(hashlib.sha256(image).hexdigest() == FD_UART42, 'FD 42 bits inconnu')
    prepare(vm, image, full_start=True, profile=cls.profile, native42=True)
    stage.use_native42()
    stage.activate_guest()
    stage.step = len(stage.path)  # La sonde minimale ne lit pas l’ADT.

    def stop(cpu, *args):
        cpu.emu_stop()

    h = vm.hook_add(uni.UC_HOOK_CODE, stop, begin=BASE, end=BASE)
    vm.ctl_flush_tb()
    vm.emu_start(HOST+START, 0, count=2000000)
    require(vm.reg_read(PC) == BASE, 'hv_start incomplet')
    vm.hook_del(h)
    vm.mem_write(BASE, struct.pack('<II', 0xd4000003, 0xd503201f))  # SMC #0, NOP
    vm.ctl_flush_tb()
    stage.prepare_secondary()
    stage.running = True
    vm.reg_write(PS, (vm.reg_read(PS) & ~31) | mode)
    entry, context = 0x300000, 0x6040
    # ADR X4, ., ADD X5, X0, #1, STR X5, [X4, #64], NOP x 5.
    vm.mem_write(entry_address(entry), struct.pack(
        '<8I', 0x10000004, 0x91000405, 0xf9002085, *[0xd503201f]*5))
    require(u64(vm, entry_address(entry)+64) == 0, 'résultat déjà présent')
    for i, value in enumerate((ON64, stage.affinities[1], entry, context)):
        vm.reg_write(X0+i, value)
    vm.hook_add(uni.UC_HOOK_CODE, stage.returning, begin=RETURN, end=RETURN)
    vm.emu_start(BASE, 0, count=2000000)
    stage.finish_secondary()
    require(stage.mode == mode, 'mode de l’appelant perdu')
    require(u64(vm, entry_address(entry)+64) == context+1, 'écriture secondaire absente')
    print('PSCI synthétique, calcul du CPU 1 visible depuis le CPU 0')
    exercise_pair(stage, entry)
    if WINPE_USB:
        exercise_spi(stage, entry)


def exercise_spi(stage, entry):
    from test_winpe_init import DIST

    def access(client, offset, word, value=0):
        cpu = client.vm
        pc = entry+128
        cpu.mem_write(entry_address(pc), struct.pack('<II', word, 0xd503201f))
        cpu.reg_write(X0, DIST+offset)
        cpu.reg_write(X0+1, value)
        marker = cpu.hook_add(uni.UC_HOOK_CODE, lambda vm, *_: vm.emu_stop(),
                              begin=pc+4, end=pc+4)
        try:
            cpu.ctl_flush_tb()
            cpu.emu_start(pc, 0, count=50000)
            require(cpu.reg_read(PC) == pc+4 and client.pending is None, 'accès SPI non repris')
            return cpu.reg_read(X0+1)
        finally:
            cpu.hook_del(marker)

    # STR W1, [X0] puis accès à la priorité sur un octet.
    ap = stage.core.stage
    access(stage, 0, 0xb9000001, 0x12)
    access(ap, 0x400+857, 0x39000001, 0x98)
    require(access(stage, 0x400+857, 0x39400001) == 0x98, 'priorité distante invisible')
    require(stage.bus.masked, 'SPI actif avant autorisation')
    access(ap, 0x100+4*26, 0xb9000001, 1 << 25)
    require(not stage.bus.masked, 'SPI non activé par le CPU 1')
    access(ap, 0x180+4*26, 0xb9000001, 1 << 25)
    require(stage.bus.masked, 'SPI non masqué par le CPU 1')
    print('SPI 857, priorité partagée et masque de la ligne USB commandé par le CPU 1')


def exercise_pair(stage, entry):
    from winpe_pair import alternate, connect
    core = stage.core.stage
    connect(stage, core)
    vms = (stage.vm, core.vm)
    from mu_boot import ADT, PCI, UART
    for address in (entry_address(ADT), PCI, UART):
        require(vms[1].mem_read(address, 32) == vms[0].mem_read(address, 32),
                'zone de plateforme absente du secondaire')
    counters = entry_address(entry)+72
    for i, cpu in enumerate(vms):
        # Chaque invité incrémente son propre compteur dans la même page.
        # MOVZ X4, #0x30, LSL #16 / LDR / ADD / STR / B vers LDR.
        offset = (9+i) << 10
        code = struct.pack('<5I', 0xd2a00604, 0xf9400085 | offset, 0x910004a5,
                           0xf9000085 | offset, 0x17fffffd)
        cpu.mem_write((BASE+4, entry_address(entry)+32)[i], code)
        cpu.ctl_flush_tb()
    samples = []

    def done():
        current = struct.unpack('<QQ', vms[0].mem_read(counters, 16))
        if all(a > b for a, b in zip(current, samples[-1] if samples else (0, 0))):
            require(vms[1].mem_read(counters, 16) == struct.pack('<QQ', *current), 'RAM divergente')
            samples.append(current)
        return len(samples) >= 3

    alternate(vms, time.monotonic()+3, done, lambda turns: None)
    require(len(samples) == 3, 'progression alternée absente')
    print('Trois relevés en hausse pour les deux compteurs partagés')


if __name__ == '__main__':
    signal.alarm(20)
    for mode in (4, 5):
        probe(Path(sys.argv[1]), Path(sys.argv[2]), mode)
    signal.alarm(0)
