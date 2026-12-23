"""Reprise de la première lecture ADT de Mu par le vecteur synchrone EL2."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile

if os.environ.get('OB_UC_EL2') not in ('1', 'irq', 'timer'):
    raise SystemExit('Utiliser OB_UC_EL2=1 avec la variante Unicorn --el2')

from mu_layout import site, sites
from mu_boot import ADT, BASE, arm, require, uni
from mu_handoff import HOST, call, main
from mu_stage2 import ADT_PAGE, LEAF, PAGE, Stage2

LLVM = Path('cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin')
VECTOR, ENTRY, RETURN = HOST+0x7000, HOST+0x7800, HOST+0x784c
BRANCH, DISPATCH = HOST+0x78b4, HOST+site(0x1f9a8)
WINDOW, SYNC = sites(0x1cfac, 0x1d0e4)
HANDLER, STATUS = 0x2500000, 0x2504000
FAULT_PC = BASE+0x11834


def compile_handler(*, remap=False, dabort=None):
    symbols = dict(hv_stage2_get_leaf=HOST+LEAF, hv_window_map_page=HOST+WINDOW,
                   hv_window_sync=HOST+SYNC, retry_status=STATUS)
    flags = ['-DREMAP_BOOT_ARGS'] if remap else []
    if dabort is not None:
        symbols['hv_handle_dabort'] = dabort
        flags.append('-DCHAIN_DABORT')
    with tempfile.TemporaryDirectory(dir='build') as tmp:
        obj, elf, binary = [Path(tmp)/('retry.'+ext) for ext in ('o', 'elf', 'bin')]
        subprocess.run(['clang', '--target=aarch64-none-elf', '-O2', '-Wall', '-Wextra', '-Werror',
                        '-ffreestanding', '-mgeneral-regs-only', '-fno-stack-protector',
                        *flags, '-c', 'port/el2_retry.c', '-o', obj], check=True)
        # La fonction auxiliaire peut être émise séparément selon les options.
        layout = Path(tmp)/'retry.ld'
        layout.write_text('SECTIONS { .text ' + hex(HANDLER) + ' : { *(.text.entry) *(.text*) } }')
        subprocess.run([LLVM/'rust-lld', '-flavor', 'gnu', '-T', layout,
                        '-e', 'retry_adt', '-o', elf, obj,
                        *[f'--defsym={k}={v:#x}' for k, v in symbols.items()]], check=True)
        symbols_out = subprocess.check_output([LLVM/'llvm-nm', '--defined-only', elf], text=True)
        require(f'{HANDLER:016x} T retry_adt' in symbols_out.splitlines(), 'entrée EL2 déplacée')
        subprocess.run([LLVM/'llvm-objcopy', '-O', 'binary', elf, binary], check=True)
        code = binary.read_bytes()
        require(0 < len(code) <= PAGE, 'taille du gestionnaire')
        return code


def bl(dest, site=BRANCH):
    delta = dest-site
    require(delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27), 'portée BL')
    return struct.pack('<I', 0x94000000 | ((delta >> 2) & 0x3ffffff))


def install(vm, code):
    # Comme pan_fixup dans startup.c, adapter le vecteur au CPU sans PAN.
    require((vm.cpr_read(3, 0, 0, 7, 1) >> 20) & 15 == 0, 'CPU avec PAN inattendu')
    require(vm.mem_read(HOST+0x78a4, 4) == struct.pack('<I', 0xd500409f), 'MSR PAN absent')
    # Remplacement du seul appel C dans la copie RAM du banc. Le vecteur,
    # la sauvegarde, le retour et les fonctions de pagination restent ceux de m1n1.
    require(vm.mem_read(BRANCH, 4) == bl(DISPATCH), 'appel hv_exc_sync inattendu')
    load_handler(vm, code)
    vm.mem_write(HOST+0x78a4, struct.pack('<I', 0xd503201f))  # NOP sur le Cortex-A57
    vm.mem_write(BRANCH, bl(HANDLER))
    vm.cpr_write(3, 4, 12, 0, 0, VECTOR)


def load_handler(vm, code):
    vm.mem_map(HANDLER, PAGE, uni.UC_PROT_READ | uni.UC_PROT_EXEC)
    vm.mem_map(STATUS, PAGE, uni.UC_PROT_READ | uni.UC_PROT_WRITE)
    vm.mem_write(HANDLER, code)


def status(vm):
    return struct.unpack('<Q', vm.mem_read(STATUS, 8))[0]


class Retry(Stage2):
    trace_prefix = 'retry.'
    remap = False
    handler = HANDLER

    def progress(self):
        return status(self.vm)

    def operations(self):
        return [(HOST+WINDOW, (ADT, ADT_PAGE)), (HOST+SYNC, (1,))]

    def install_handler(self):
        install(self.vm, compile_handler(remap=self.remap))

    def route(self):
        return [(self.handler, 0, ())] + [(pc, 1, args) for pc, args in self.operations()]

    def activate_guest(self):
        vm = self.vm
        self.install_handler()
        require(call(vm, WINDOW, ADT, 0) == 1 and self.leaf(ADT) is None, 'retrait de la page ADT')
        # Adresses observées et état du gestionnaire (initial, occupé, terminé).
        self.path = [(FAULT_PC, 0, ()), (VECTOR+0x400, 0, ()), (ENTRY, 0, ())]
        self.path.extend(self.route())
        self.path.extend([(RETURN, 2, ()), (FAULT_PC, 2, ()), (FAULT_PC+4, 2, ())])
        self.step = 0
        self.h = [vm.hook_add(uni.UC_HOOK_CODE, self.observe, begin=a, end=a)
                  for a in {address for address, _, _ in self.path}]
        super().activate_guest()

    def observe(self, vm, pc, size, data):
        if self.step >= len(self.path):
            return
        mode = 5 if pc in (FAULT_PC, FAULT_PC+4) else 9
        require(vm.reg_read(arm.UC_ARM64_REG_PSTATE) & 0x1f == mode, 'niveau EL inattendu')
        expected, state, args = self.path[self.step]
        require((pc, self.progress()) == (expected, state), 'ordre ou état de reprise EL2')
        for index, value in enumerate(args):
            require(vm.reg_read(arm.UC_ARM64_REG_X0+index) == value, 'argument de pagination EL2')
        if pc == FAULT_PC:
            regs = [arm.UC_ARM64_REG_X0+i for i in range(29)]
            regs.extend([arm.UC_ARM64_REG_FP, arm.UC_ARM64_REG_LR,
                         arm.UC_ARM64_REG_SP, arm.UC_ARM64_REG_PSTATE])
            state = tuple(vm.reg_read(reg) for reg in regs)
            if self.step == 0:
                self.saved = state
            else:
                require(state == self.saved, 'contexte EL1 altéré')
                del self.saved
        if pc == FAULT_PC+4:
            value = struct.unpack('<I', vm.mem_read(ADT_PAGE, 4))[0]
            require(value and vm.reg_read(arm.UC_ARM64_REG_X9) == value, 'lecture ADT non rejouée')
        self.step += 1

    def verify_guest(self):
        for h in self.h:
            self.vm.hook_del(h)
        require(self.step == len(self.path) and self.progress() == 2, 'reprise EL2 absente')
        super().verify_guest()
        print('Faute ADT → vecteur EL2 → page restaurée → ERET → même LDR exécuté')


if __name__ == '__main__':
    main(stage2=Retry)
