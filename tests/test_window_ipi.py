"""Le primaire demande un changement, les autres ne font aucun appel EL2."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import json
import os
from pathlib import Path
import struct
import sys
import threading

if os.environ.get('OB_UC_IPI') not in ('1', 'sgi', 'multi'):
    raise SystemExit('Utiliser OB_UC_IPI=1 OB_UC_EL2=timer')
import test_window_smp as w
from test_window_auto import MASK, END
from test_mu_psci import TPIDR
from mu_boot import arm, require, uni
from mu_console import PC, PS
from mu_handoff import HOST, ERET, Profile, call, load_host, relocate
from mu_retry import VECTOR
from mu_start import BOOT_CPU, MPIDR, X0
from mu_stage2 import HCR, PAGE, POOL, VTCR, VTTBR
from mu_sync import IN_GUEST, u64
from topology import FIXTURE, validate
from unicorn.unicorn_py3.unicorn import uclib

IPI = Profile('audit/t6040-ipi.sha256', 0x8fc58, 0x951c0, 0x5bde8, 0x45604,
              0x65814, 0x6cac0, 0x6187c, 0x48330)
ARM, SMC, HOLD, FLUSH = 0x79400, HOST+0x79af8, HOST+0x79684, HOST+0x79098
FAILED, RELEASE = HOST+0x116440, HOST+0x116530
TLBI, RV, FIQ = HOST+0x79120, HOST+0x18f00, HOST+0x23a14
CLEAR, SET = HOST+0x79880, HOST+0x79a5c
SEND, FEATURES = HOST+0x5bb64, HOST+0xf9690
LINK, COUNT = uclib.uc_ob_link, uclib.uc_ob_count
LINK.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint64, ctypes.c_void_p]
LINK.restype = ctypes.c_int
COUNT.argtypes = [ctypes.c_void_p, ctypes.c_uint]
COUNT.restype = ctypes.c_uint


class Tables(w.Tables):
    profile = IPI


def run(ref, fault=0, rounds=16, spin=False):
    lost = fault == 3
    memory = w.Memory()
    vm = uni.Uc(uni.UC_ARCH_ARM64, uni.UC_MODE_ARM)
    vm.ctl_set_cpu_model(Tables.cpu_model)
    vm.shared_ram = memory
    vm.cpr_write(3, 6, 1, 1, 0, 0x401)
    relocate(vm, load_host(ref, IPI), IPI)
    table = Tables(vm)
    memory.map(vm, w.CODE, PAGE)
    memory.map(vm, w.PA, 2*PAGE)
    flags = ['-DOB_SPIN'] if spin else []
    vm.mem_write(w.CODE, w.guest(*flags, source='port/ipi_guest.S'))
    vm.mem_write(BOOT_CPU, bytes(4))
    table.map(w.CODE, w.CODE, PAGE)
    table.map(w.IPA, w.PA, PAGE)
    vm.mem_write(IN_GUEST, struct.pack('<Q', MASK))
    vm.mem_write(FEATURES, struct.pack('<Q', w.STATE))
    require(not call(vm, ARM, 1), 'activation sans fast_ipi')
    vm.mem_write(w.STATE+13, b'\1')
    # Les pauses de l'ordonnanceur hôte comptent dans le budget de boucle EL2.
    budget = 50000000 if fault else 100000000
    require(call(vm, ARM, budget) == 1, 'armement EL2')
    for addr, op in [(TLBI, 0xd50c83df), (CLEAR, 0xf8f512c8), (SET, 0xf8f532c8),
                     (SEND+0x40, 0xd51df028)]:
        require(vm.mem_read(addr, 4) == struct.pack('<I', op), 'site EL2 inconnu')
    cores = [vm]+[memory.core(table) for _ in w.SLOTS[1:]]
    rows = json.loads(FIXTURE.read_text())
    validate(rows)
    for i, cpu in enumerate(cores[1:], 1):
        slot = w.SLOTS[i]
        require(slot == rows[i]['cpu_id'], 'topologie')
        vm.mem_write(MPIDR+64*slot, struct.pack('<Q', rows[i]['reg']))
        if lost and i == 11:
            continue  # La dernière route n'existe pas sur le bus de test.
        route = rows[i]['cluster'] << 16 | (i % 4)
        require(LINK(vm._uch, slot, route, cpu._uch) == 1, 'liaison IPI')
        require(not LINK(vm._uch, slot, route, cpu._uch), 'route dupliquée')
    counts, arrivals = [0]*12, [0]*12
    held = threading.Event()
    start = threading.Barrier(12, timeout=5)
    rendezvous, sent = [], []

    def observe(cpu, pc, size, i):
        if pc == END:
            cpu.emu_stop()
            return
        require(cpu.reg_read(PS) & 31 == 9, 'exécution hors EL2')
        if pc == HOLD:
            held.set()
            if lost and i == 0:
                # Terminer la mesure seulement après la décision irréversible EL2.
                cores[-1].emu_stop()
            cpu.emu_stop()
        elif pc == RV:
            require(i == 0 and not u64(cpu, IN_GUEST), 'rendez-vous anticipé')
            rendezvous.append(i)
        elif pc == TLBI:
            counts[i] += 1
        elif pc == SEND:
            require(i == 0, 'envoi hors primaire')
            sent.append(cpu.reg_read(X0))
        elif pc in (SMC, FIQ):
            require((i == 0) == (pc == SMC), 'sortie non conforme')
            arrivals[i] += 1
        if i == 11 and ((fault == 1 and pc == FIQ) or (fault == 2 and pc == FLUSH)):
            require(held.wait(timeout=7), 'échéance non détectée')
        # Unicorn décompose les instructions LSE entre moteurs.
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
        cpu.cpr_write(*HCR, (1 << 31) | (1 << 19) | (1 << 3) | 1)
        cpu.cpr_write(3, 4, 4, 0, 0, 0x3c5)
        cpu.cpr_write(3, 4, 4, 0, 1, w.CODE)
        for reg, value in enumerate((w.IPA, 1, i, rounds+1)):
            cpu.reg_write(X0+reg, value)
        for pc in (END, SMC, HOLD, FLUSH, RV, TLBI, CLEAR, CLEAR+4, SET, SET+4, SEND, FIQ):
            cpu.hook_add(uni.UC_HOOK_CODE, observe, i, begin=pc, end=pc)
        start.wait()
        try:
            cpu.emu_start(HOST+ERET, 0, timeout=12000000)
        except Exception as exc:
            raise RuntimeError(f'CPU {i} PC {cpu.reg_read(PC):#x}') from exc
        return cpu.reg_read(PC), cpu.reg_read(PS) & 31

    with ThreadPoolExecutor(max_workers=12) as pool:
        result = list(pool.map(execute, range(12)))
    failure = u64(vm, FAILED)
    if lost:
        require(failure == 1 and not u64(vm, RELEASE) and not rendezvous and not any(counts),
                'publication malgré une IPI perdue')
        require(result[:11] == [(HOLD, 9)]*11 and result[11][1] == 5 and
                w.CODE <= result[11][0] < END and u64(vm, IN_GUEST) == 1 << w.SLOTS[-1],
                'état de la cible isolée')
        require(sent == list(w.SLOTS[1:]) and arrivals == [1]*11+[0] and
                COUNT(vm._uch, 0) == 11 and COUNT(vm._uch, 1) == 1 and
                all(COUNT(cpu._uch, 3) == 1 for cpu in cores[1:-1]), 'route IPI perdue')
        require(table.leaf(w.IPA) == (w.PA | 0x7ff, 14) and u64(vm, w.PA+11*128) == 1,
                'ancienne page inaccessible')
        print('IPI perdue, 11 CPU en EL2, cible en EL1, ancienne page conservée')
        return
    n = 1 if fault else rounds
    require(failure == fault and result == ([(HOLD, 9)] if fault else [(END, 5)])*12,
            f'cause {failure}, masque {u64(vm, IN_GUEST):#x}, PC {[hex(pc) for pc, _ in result]}, arrivées {arrivals}, TLBI {counts}')
    require(sent == list(w.SLOTS[1:])*n and arrivals == [n]*12, 'destinataires IPI')
    require(COUNT(vm._uch, 0) == 11*n and COUNT(vm._uch, 1) == 0, 'émission IPI')
    for cpu in cores[1:]:
        require([COUNT(cpu._uch, j) for j in (2, 3, 4)] == [n, n, 0], 'acquittement IPI')
    require(u64(vm, RELEASE) == (0 if fault else rounds) and
            u64(vm, IN_GUEST) == (0 if fault else MASK), 'reprise interdite')
    steps = fault-1 if fault else rounds
    require(len(rendezvous) == steps and counts == [steps]*12, 'étapes du rendez-vous')
    if fault:
        expected = (w.PA | 0x7ff, 14) if fault == 1 else None
        require(table.leaf(w.IPA) == expected, 'traduction après expiration')
        print('IPI retardée, étape', fault, '12 CPU maintenus en EL2')
        return
    if spin:
        require(all(cpu.reg_read(X0+6) == rounds+1 for cpu in cores[1:]), 'page finale')
        print('Sans confirmation EL1', n, 'changements, IPI', len(sent), 'TLBI', sum(counts))
        return
    for gen in (rounds, rounds+1):
        for i in range(12):
            addr = w.PA+((gen-1) % 2)*PAGE+128*i
            require(u64(vm, addr) == gen, 'lecture de page périmée')
    print('SMC du primaire', n, 'IPI acquittées', len(sent), 'TLBI', sum(counts))


if __name__ == '__main__':
    for fault in (0, 1, 2, 3):
        run(Path(sys.argv[1]), fault)
    run(Path(sys.argv[1]), rounds=64, spin=True)
