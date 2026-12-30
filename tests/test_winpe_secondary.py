"""Régression PSCI à deux, quatre et huit moteurs, code invité synthétique, sans média Windows."""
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


def probe(ref, fd, mode, count=2):
    from mu_layout import WINPE_USB
    from winpe_usb import with_usb
    cls = with_secondary(with_usb(Kernel) if WINPE_USB else Kernel, ref, count)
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
    vm.hook_add(uni.UC_HOOK_CODE, stage.returning, begin=RETURN, end=RETURN)
    from winpe_pair import connect
    entry = 0x300000
    order = {2: [1], 4: [1, 3, 2], 8: [4, 1, 7, 3, 6, 2, 5]}
    for index in order[count]:
        # Une adresse et un contexte distincts par appel, y compris hors ordre.
        ipa, context = entry+0x1000*(index-1), 0x603f+index
        pa = entry_address(ipa)
        # ADR X4, ., ADD X5, X0, #1, STR X5, [X4, #64], NOP x 5.
        vm.mem_write(pa, struct.pack(
            '<8I', 0x10000004, 0x91000405, 0xf9002085, *[0xd503201f]*5))
        require(u64(vm, pa+64) == 0, 'résultat déjà présent')
        for i, value in enumerate((ON64, stage.affinities[index], ipa, context)):
            vm.reg_write(X0+i, value)
        vm.emu_start(BASE, 0, count=2000000)
        stage.finish_secondary()
        require(stage.mode == mode, 'mode de l’appelant perdu')
        require(u64(vm, pa+64) == context+1, 'écriture secondaire absente')
        connect(stage, stage.core.stage, index)
        print(f'PSCI synthétique, calcul du CPU {index} visible depuis le CPU 0')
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
    index = 4 if stage.engines == 8 else 1
    ap = stage.cores[index].stage
    access(stage, 0, 0xb9000001, 0x12)
    access(ap, 0x400+857, 0x39000001, 0x98)
    require(access(stage, 0x400+857, 0x39400001) == 0x98, 'priorité distante invisible')
    require(stage.bus.masked, 'SPI actif avant autorisation')
    access(ap, 0x100+4*26, 0xb9000001, 1 << 25)
    require(not stage.bus.masked, f'SPI non activé par le CPU {index}')
    access(ap, 0x180+4*26, 0xb9000001, 1 << 25)
    require(stage.bus.masked, f'SPI non masqué par le CPU {index}')
    print('SPI 857, priorité partagée et masque de la ligne USB commandé par le CPU', index)


def exercise_pair(stage, entry):
    from winpe_pair import alternate
    vms = [stage.links[i].vm for i in range(stage.engines)]
    from mu_boot import ADT, PCI, UART
    for address in (entry_address(ADT), PCI, UART):
        require(all(cpu.mem_read(address, 32) == vms[0].mem_read(address, 32) for cpu in vms[1:]),
                'zone de plateforme absente du secondaire')
    counters = entry_address(entry)+72
    for i, cpu in enumerate(vms):
        # Chaque invité incrémente son propre compteur dans la même page.
        # MOVZ X4, #0x30, LSL #16 / LDR / ADD / STR / B vers LDR.
        offset = (9+i) << 10
        code = struct.pack('<5I', 0xd2a00604, 0xf9400085 | offset, 0x910004a5,
                           0xf9000085 | offset, 0x17fffffd)
        cpu.mem_write(entry_address(entry+(i-1)*0x1000)+32 if i else BASE+4, code)
        cpu.ctl_flush_tb()
    samples = []
    layout = struct.Struct(f'<{len(vms)}Q')

    def done():
        raw = vms[0].mem_read(counters, layout.size)
        current = layout.unpack(raw)
        if all(a > b for a, b in zip(current, samples[-1] if samples else [0]*len(vms))):
            require(all(cpu.mem_read(counters, layout.size) == raw for cpu in vms[1:]),
                    'RAM divergente')
            samples.append(current)
        return len(samples) >= 3

    alternate(vms, time.monotonic()+3, done, lambda turns: None)
    require(len(samples) == 3, 'progression alternée absente')
    print('Trois relevés en hausse pour', len(vms), 'compteurs partagés')


if __name__ == '__main__':
    signal.alarm(20)
    for mode in (4, 5):
        for count in (2, 4, 8):
            probe(Path(sys.argv[1]), Path(sys.argv[2]), mode, count)
    signal.alarm(0)
