"""Retrait, invalidation sur chaque moteur, puis publication de la nouvelle page."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading

import test_hv_timer as t
from mu_boot import arm, require, uni
from mu_handoff import HOST, ERET, Profile, call, load_host, relocate
from mu_start import BOOT_CPU
from mu_stage2 import HCR, PAGE, POOL, VTCR, VTTBR, Stage2

DIST = Profile('audit/t6040-dist.sha256', 0x8fc30, 0x95198, 0x5ba9c,
               0x452b8, 0x654c8, 0x6c774, 0x61530, 0x47fe4)
STOP, BREAK, FLUSH, PUBLISH = 0x78a20, 0x78ac0, 0x78d4c, 0x78dfc
TLBI = HOST+0x78dd4
CODE, IPA, PA = 0x700000000, 0x700008000, 0x710000000
STATE, EXIT = HOST+0xe10000, HOST+0xe20000
SLOTS = t.SLOTS


class Memory(t.Shared):
    extra_regions = (CODE, PA)


class Tables(Stage2):
    profile = DIST
    pt_init, map_hw, get_leaf, translate = 0x1ccd0, 0x1d198, 0x1d578, 0x1d888
    cpu_model = arm.UC_CPU_ARM64_MAX


def guest(*flags, source='port/window_guest.S'):
    with tempfile.TemporaryDirectory(dir='build') as d:
        obj, raw = Path(d)/'guest.o', Path(d)/'guest.bin'
        subprocess.run(['clang', '--target=aarch64-none-elf', '-c', *flags, source,
                        '-o', obj], check=True)
        subprocess.run(['cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin/llvm-objcopy',
                        '-O', 'binary', '-j', '.text', obj, raw], check=True)
        return raw.read_bytes()


def run(ref, rounds=16):
    memory = Memory()
    vm = uni.Uc(uni.UC_ARCH_ARM64, uni.UC_MODE_ARM)
    vm.ctl_set_cpu_model(Tables.cpu_model)
    vm.shared_ram = memory
    vm.cpr_write(3, 6, 1, 1, 0, 0x401)
    relocate(vm, load_host(ref, DIST), DIST)
    table = Tables(vm)
    memory.map(vm, CODE, PAGE)
    memory.map(vm, PA, 2*PAGE)
    vm.mem_write(CODE, guest())
    vm.mem_write(BOOT_CPU, bytes(4))
    table.map(CODE, CODE, PAGE)
    table.map(IPA, PA, PAGE)
    require(table.leaf(IPA) == (PA | 0x7ff, 14), 'page initiale')
    require(vm.mem_read(TLBI, 4) == struct.pack('<I', 0xd50c83df), 'TLBI inattendu')
    require(len(SLOTS) == len(set(SLOTS)) == 12, 'topologie')
    cores = [vm]+[memory.core(table) for _ in SLOTS[1:]]
    counts = [0]*12

    def invalidate(cpu, pc, size, i):
        require(cpu.reg_read(t.PS) & 31 == 9, 'TLBI hors EL2')
        counts[i] += 1

    for i, cpu in enumerate(cores):
        cpu.reg_write(arm.UC_ARM64_REG_SP, HOST+0xd00000+SLOTS[i]*PAGE)
        cpu.cpr_write(*t.TPIDR, SLOTS[i])
        cpu.cpr_write(3, 4, 12, 0, 0, EXIT)
        cpu.cpr_write(*VTCR, 0x4b594)
        cpu.cpr_write(*VTTBR, POOL)
        cpu.cpr_write(*HCR, (1 << 31) | (1 << 19) | 1)
        cpu.hook_add(uni.UC_HOOK_CODE, invalidate, i, begin=TLBI, end=TLBI)

    def visit(i):
        cpu = cores[i]
        cpu.cpr_write(3, 4, 4, 0, 0, 0x3c5)
        cpu.cpr_write(3, 4, 4, 0, 1, CODE)
        for reg, value in enumerate((IPA, generation, i)):
            cpu.reg_write(t.X0+reg, value)
        barrier.wait()
        cpu.emu_start(HOST+ERET, EXIT+0x400, timeout=3000000)
        require(cpu.reg_read(t.PC) == EXIT+0x400 and cpu.reg_read(t.PS) & 31 == 9 and
                cpu.cpr_read(3, 4, 5, 2, 0) >> 26 == 0x17 and cpu.reg_read(t.X0) == 1 and
                cpu.reg_read(t.X0+8) == 12, f'lecture incohérente CPU {i}, tour {generation}')

    with ThreadPoolExecutor(max_workers=12) as pool:
        for generation in range(1, rounds+2):
            current = PA+((generation-1) % 2)*PAGE
            other = PA+(generation % 2)*PAGE
            snapshot = bytes(vm.mem_read(other, PAGE))
            vm.mem_write(current, struct.pack('<Q', generation))
            barrier = threading.Barrier(12, timeout=5)
            list(pool.map(visit, range(12)))
            require(snapshot == vm.mem_read(other, PAGE), 'ancienne page modifiée')
            for i in range(12):
                tag = generation*256+i
                require(vm.mem_read(current+128*(i+1), 24) ==
                        struct.pack('<3Q', generation, tag, tag ^ ((1<<64)-1)), 'contenu physique')
            if generation > rounds:
                break
            late = generation % 11 + 1
            rest = [cpu for i, cpu in enumerate(cores) if i != late]
            for cpu in rest:
                require(call(cpu, STOP, STATE, generation) == 1, 'arrêt refusé')
            require(not call(vm, BREAK, STATE, IPA, current, other) and
                    table.leaf(IPA) == (current | 0x7ff, 14), 'retrait anticipé')
            require(call(cores[late], STOP, STATE, generation) == 1 and
                    not call(cores[late], BREAK, STATE, IPA, current, other) and
                    not call(vm, BREAK, STATE, IPA, current, other+1) and
                    not call(vm, BREAK, STATE, IPA, other, current) and
                    call(vm, BREAK, STATE, IPA, current, other) == 1 and
                    table.leaf(IPA) is None, 'retrait')
            for cpu in rest:
                require(call(cpu, FLUSH, STATE, generation) == 1, 'invalidation refusée')
            require(not call(cores[late], FLUSH, STATE, generation-1) and
                    not call(vm, PUBLISH, STATE, generation) and not table.leaf(IPA),
                    'publication anticipée ou ancien accusé accepté')
            require(call(cores[late], FLUSH, STATE, generation) == 1 and
                    not call(cores[late], PUBLISH, STATE, generation) and
                    call(vm, PUBLISH, STATE, generation) == 1 and
                    not call(vm, PUBLISH, STATE, generation) and
                    table.leaf(IPA) == (other | 0x7ff, 14), 'publication')
    require(counts == [rounds]*12, 'TLBI manquant ou répété')
    print('Stage 2, 12 CPU, changements', rounds, 'TLBI', sum(counts),
          'lectures croisées incluant la cellule locale', (rounds+1)*144)


if __name__ == '__main__':
    run(Path(sys.argv[1]))
