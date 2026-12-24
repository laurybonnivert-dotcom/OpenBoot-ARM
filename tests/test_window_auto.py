"""Une entrée par CPU. Les SMC et les retours sont traités dans m1n1."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import struct
import sys
import threading

import test_window_smp as w
from mu_console import PC, PS
from mu_retry import VECTOR
from test_mu_psci import TPIDR
from mu_boot import arm, require, uni
from mu_handoff import HOST, ERET, Profile, call, load_host, relocate
from mu_start import BOOT_CPU, X0
from mu_sync import IN_GUEST, u64
from mu_stage2 import HCR, PAGE, POOL, VTCR, VTTBR

SYNC42 = Profile('audit/t6040-sync42.sha256', 0x8fc48, 0x951b0, 0x5bae4, 0x45300,
                 0x65510, 0x6c7bc, 0x61578, 0x4802c)
ARM, SMC, HOLD, FLUSH = 0x790fc, 0x794ec, 0x79368, 0x78d94
FAILED, RELEASE = HOST+0x116440, HOST+0x116528
TLBI, RV = HOST+0x78e1c, HOST+0x18f00
CLEAR, SET = HOST+0x7959c, HOST+0x79670
END = w.CODE+0x100
MASK = sum(1 << slot for slot in w.SLOTS)


class Tables(w.Tables):
    profile = SYNC42


def run(ref, fault=0, rounds=16):
    memory = w.Memory()
    vm = uni.Uc(uni.UC_ARCH_ARM64, uni.UC_MODE_ARM)
    vm.ctl_set_cpu_model(Tables.cpu_model)
    vm.shared_ram = memory
    vm.cpr_write(3, 6, 1, 1, 0, 0x401)
    relocate(vm, load_host(ref, SYNC42), SYNC42)
    table = Tables(vm)
    memory.map(vm, w.CODE, PAGE)
    memory.map(vm, w.PA, 2*PAGE)
    vm.mem_write(w.CODE, w.guest('-DOB_SYNC'))
    vm.mem_write(BOOT_CPU, bytes(4))
    table.map(w.CODE, w.CODE, PAGE)
    table.map(w.IPA, w.PA, PAGE)
    require(not call(vm, ARM, 1), 'admission incomplète acceptée')
    vm.mem_write(IN_GUEST, struct.pack('<Q', MASK))
    require(call(vm, ARM, 50000000) == 1 and
            not call(vm, ARM, 1), 'armement EL2')
    for addr, op in [(TLBI, 0xd50c83df), (CLEAR, 0xf8f612e8), (SET, 0xf8f632e8)]:
        require(vm.mem_read(addr, 4) == struct.pack('<I', op), 'site EL2 inconnu')
    cores = [vm]+[memory.core(table) for _ in w.SLOTS[1:]]
    counts, arrivals = [0]*12, [0]*12
    held = threading.Event()
    start = threading.Barrier(12, timeout=5)
    rendezvous = []

    def observe(cpu, pc, size, i):
        if pc == END:
            cpu.emu_stop()
            return
        require(cpu.reg_read(PS) & 31 == 9, 'exécution hors EL2')
        if pc == HOST+HOLD:
            held.set()
            cpu.emu_stop()
        elif pc == RV:
            require(i == 0 and not u64(cpu, IN_GUEST), 'rendez-vous prématuré')
            rendezvous.append(i)
        elif pc == TLBI:
            counts[i] += 1
        elif pc == HOST+SMC:
            arrivals[i] += 1
        if i == 11 and ((fault == 1 and pc == HOST+SMC) or (fault == 2 and pc == HOST+FLUSH)):
            require(held.wait(timeout=6), 'échéance non détectée')
        # Unicorn décompose les opérations LSE entre moteurs indépendants.
        # Sérialiser ces deux instructions seules, sans écrire le masque.
        if pc in (CLEAR, SET):
            require(memory.mask_lock.acquire(timeout=3), 'attente LSE')
        elif pc in (CLEAR+4, SET+4):
            memory.mask_lock.release()

    def execute(i):
        cpu, slot = cores[i], w.SLOTS[i]
        cpu.reg_write(arm.UC_ARM64_REG_SP, HOST+0xd00000+slot*PAGE)
        cpu.cpr_write(*TPIDR, slot)
        cpu.cpr_write(3, 4, 12, 0, 0, VECTOR)
        cpu.cpr_write(*VTCR, 0x4b594)
        cpu.cpr_write(*VTTBR, POOL)
        cpu.cpr_write(*HCR, (1 << 31) | (1 << 19) | 1)
        cpu.cpr_write(3, 4, 4, 0, 0, 0x3c5)
        cpu.cpr_write(3, 4, 4, 0, 1, w.CODE)
        for reg, value in enumerate((w.IPA, 1, i, rounds+1)):
            cpu.reg_write(X0+reg, value)
        for pc in (END, HOST+SMC, HOST+HOLD, HOST+FLUSH, RV, TLBI, CLEAR, CLEAR+4, SET, SET+4):
            cpu.hook_add(uni.UC_HOOK_CODE, observe, i, begin=pc, end=pc)
        start.wait()
        cpu.emu_start(HOST+ERET, 0, timeout=10000000)
        return cpu.reg_read(PC), cpu.reg_read(PS) & 31

    with ThreadPoolExecutor(max_workers=12) as pool:
        result = list(pool.map(execute, range(12)))
    failure = u64(vm, FAILED)
    require(failure == fault and result == ([(HOST+HOLD, 9)] if fault else [(END, 5)])*12,
            f'cause {failure}, PC {[hex(pc) for pc, _ in result]}, arrivées {arrivals}, TLBI {counts}')
    require(u64(vm, RELEASE) == (0 if fault else rounds) and
            u64(vm, IN_GUEST) == (0 if fault else MASK), 'reprise interdite')
    if fault:
        require(arrivals == [1]*12 and len(rendezvous) == fault-1, 'phase du retard')
        require(counts == [fault-1]*12, 'invalidation manquante ou anticipée')
        expected = (w.PA | 0x7ff, 14) if fault == 1 else None
        require(table.leaf(w.IPA) == expected, 'traduction après expiration')
        print('Retard', fault, '12 CPU maintenus en EL2')
        return
    require(counts == arrivals == [rounds]*12 and len(rendezvous) == rounds, 'comptages EL2')
    for gen in (rounds, rounds+1):
        for i in range(12):
            tag = 256*gen+i
            addr = w.PA+((gen-1) % 2)*PAGE+128*(i+1)
            require(vm.mem_read(addr, 24) == struct.pack('<3Q', gen, tag, ~tag & ((1<<64)-1)),
                    'cellule incohérente')
    print('Rendez-vous autonomes', len(rendezvous), 'SMC', sum(arrivals), 'TLBI', sum(counts))


if __name__ == '__main__':
    for fault in (0, 1, 2):
        run(Path(sys.argv[1]), fault)
