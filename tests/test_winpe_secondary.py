"""Régression PSCI à deux moteurs, code invité synthétique, sans média Windows."""
import hashlib
from pathlib import Path
import signal
import struct
import sys

from test_winpe_init import Kernel
from winpe_smp import Memory, with_secondary, entry_address, RETURN
from mu_boot import BASE, platform_vm, require, uni
from mu_console import PC, PS
from mu_handoff import FD_UART42, HOST, load_host, prepare, relocate
from mu_start import START, X0
from mu_sync import u64
from test_mu_psci import ON64


def probe(ref, fd, mode):
    cls = with_secondary(Kernel, ref)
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


if __name__ == '__main__':
    signal.alarm(20)
    for mode in (4, 5):
        probe(Path(sys.argv[1]), Path(sys.argv[2]), mode)
    signal.alarm(0)
