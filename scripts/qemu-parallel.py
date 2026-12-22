"""Exécuter les fonctions de récupération du profil J614s sous TCG multithread."""
from pathlib import Path
import runpy
import subprocess as sp
import tempfile

tools = runpy.run_path('scripts/qemu-smp.py')
out = Path(tempfile.mkdtemp(dir='build', prefix='parallel.'))
for late, verdict in ((False, 'FIVE_OK'), (True, 'FOUR_OK ONE_ISOLATED')):
    folder = out/('late' if late else 'normal')
    folder.mkdir()
    objects = []
    for path in ('tests/qemu_smp.S', 'tests/qemu_parallel.c', 'port/topology.c'):
        obj = folder/(Path(path).name+'.o')
        sp.run(['clang', '--target=aarch64-none-elf', '-O2', '-mgeneral-regs-only',
                '-mstrict-align', '-ffreestanding', '-fno-stack-protector', '-Iport',
                '-Wall', '-Wextra', '-Werror', '-DOB_POLL_LIMIT=2000000u',
                *(['-DOB_LATE'] if late else []), '-c', path, '-o', obj], check=True)
        objects.append(obj)
    sp.run([tools['LLVM']/'rust-lld', '-flavor', 'gnu', '-T', 'tests/qemu_smp.ld',
            '-o', folder/'probe.elf', *objects], check=True)
    tools['run'](folder, True, ['SMP START', 'SMP '+verdict], multi=True)
