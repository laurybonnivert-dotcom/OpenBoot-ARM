"""Start secondary CPUs in a diskless QEMU virt guest, independently of EDK2."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile
import time

from irq_sources import extract

QEMU = Path('cache/qemu-lab/current/out/qemu-system-aarch64')
LLVM = Path('cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin')


def build(out, wrong_target=False, reverse_priority=False):
    flags = ['-DOB_SGI_WRONG_TARGET'] if wrong_target else []
    if reverse_priority:
        flags.append('-DOB_IRQ_REVERSE_PRIORITY')
    helper = extract(out)/'src'
    flags.extend(['-I', helper, '-DHV_SGI_TARGET_HOST_TEST'])
    objects = []
    for path in ('tests/qemu_smp.S', 'tests/qemu_smp.c', 'tests/qemu_sgi.c', 'tests/qemu_irq.c',
                 'port/sgi.c', 'port/topology.c', helper/'hv_sgi_target.c'):
        obj = out / (Path(path).name + '.o')
        sp.run(['clang', '--target=aarch64-none-elf', '-O2', '-mgeneral-regs-only',
                '-mstrict-align', '-ffreestanding', '-fno-stack-protector', '-Iport',
                '-Wall', '-Wextra', '-Werror', *flags, '-c', path, '-o', obj], check=True)
        objects.append(obj)
    sp.run([LLVM/'rust-lld', '-flavor', 'gnu', '-T', 'tests/qemu_smp.ld',
            '-o', out/'probe.elf', *objects], check=True)


def expected(folder):
    table = (folder/'madt.aml').read_bytes()
    pins = dict(s.split()[::-1] for s in Path('audit/t6040-acpi.sha256').read_text().splitlines())
    if hashlib.sha256(table).hexdigest() != pins['madt.aml']:
        raise ValueError('unexpected MADT')
    rows = json.loads(Path('tests/j614s-cpus.json').read_text())
    lines = ['SMP START']
    for uid in range(12):
        model = struct.unpack_from('<Q', table, 44 + 80*uid + 68)[0]
        if rows[uid]['logical'] != uid:
            raise ValueError('unexpected CPU fixture')
        lines.append(f"CPU {uid:04x} {uid:04x} {model:08x} {rows[uid]['cpu_id']:04x}")
    # Independent UID sets, physical IDs from the macOS fixture only.
    for pair in ((1, 3), (4, 6), (8, 11), (8, 11), range(1, 12)):
        guest = sum(1 << uid for uid in pair)
        host = sum(1 << rows[uid]['cpu_id'] for uid in pair)
        lines.append(f'SGI {guest:04x} {host:04x} {guest:04x}')
    for sender, uids, trace in ((8, (), 0), (8, set(range(12)) - {8}, 3), (11, (0, 2), 0x443)):
        guest = sum(1 << uid for uid in uids)
        host = sum(1 << rows[uid]['cpu_id'] for uid in uids)
        lines.append(f'IRQ {sender:04x} {guest:04x} {host:04x} {trace:04x}')
    return lines + ['SMP COMPLETE']


def run(out, complete, expected_lines, *, multi=False):
    cpus = '12,sockets=1,clusters=3,cores=4,threads=1' if complete else '11'
    cmd = [QEMU, '-machine', 'virt,gic-version=3,virtualization=off,secure=off',
           '-cpu', 'max', '-accel', 'tcg,thread=multi' if multi else 'tcg', '-m', '128M', '-smp', cpus, '-nodefaults',
           '-no-user-config', '-nic', 'none', '-display', 'none', '-monitor', 'none',
           '-serial', 'stdio', '-kernel', out/'probe.elf']
    log = out / ('twelve.log' if complete else 'eleven.log')
    with log.open('xb') as f:
        proc = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=f, stderr=sp.STDOUT)
        try:
            end = time.monotonic() + 15
            while proc.poll() is None and time.monotonic() < end:
                serial = log.read_bytes()
                if serial.count(b'SMP ') >= 2 and serial.endswith(b'\n'):
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError(f'no completion in {log}')
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(5)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    lines = log.read_text().splitlines()
    if lines and lines[-1].startswith('qemu-system-aarch64: terminating on signal 15'):
        lines.pop()
    if lines != expected_lines:
        raise ValueError(f'{log}: {lines}')
    print(f'{log}: {lines[-1]}', flush=True)


def main(folder):
    out = Path(tempfile.mkdtemp(dir='build', prefix='smp.'))
    print(out, flush=True)
    lines = expected(folder)
    build(out)
    run(out, True, lines)
    run(out, False, ['SMP START', 'SMP MISSING_LAST'])
    fault = out/'wrong-target'
    fault.mkdir()
    build(fault, wrong_target=True)
    # A host mask of 0x2400 reaches UID 10 only. UID 13 is absent in virt.
    first_sparse = lines.index('SGI 0900 2400 0900')
    run(fault, True, lines[:first_sparse] + ['SMP SGI_MISMATCH 0900 0400'])
    priority = out/'reverse-priority'
    priority.mkdir()
    build(priority, reverse_priority=True)
    run(priority, True, lines[:-2] + ['IRQ 000b 0005 0005 0344', 'SMP IRQ_ORDER 0443 0344'])


if __name__ == '__main__':
    main(Path(sys.argv[1]))
