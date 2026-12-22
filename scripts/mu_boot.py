"""Exécution locale du FD Mu de repli dans Unicorn, du point d'entrée au shell."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tempfile

from mu_volume import FD_HASH, GIC36, require, tables, variant
from topology import validate

uc = Path('cache/uc-lab').resolve()
os.environ['LIBUNICORN_PATH'] = str(uc/'out')
sys.path.insert(0, str(uc))
import unicorn as uni
from unicorn import arm64_const as arm

BASE, ADT, ARGS = 0x8510b4000, 0x851000000, 0x8533e8000
RAM, END, FB = 0x850000000, 0xa00000000, 0x85f000000
DISK, UART, PCI = 0x860000000, 0x235200000, 0x690000000
PASS, FAIL = b'OB_MU_ACPI_12_OK', b'OB_MU_ACPI_MISMATCH'
COMMANDS = b'@echo -off\r\nver\r\nfs2:\\EFI\\BOOT\\OBPROBE.EFI\r\n'


def adt(lab):
    def node(name, props=(), children=()):
        items = [('name', name.encode()+b'\0'), *props]
        data = bytearray(struct.pack('<II', len(items), len(children)))
        for key, value in items:
            data.extend(struct.pack('<32sI', key.encode(), len(value)))
            data.extend(value.ljust((len(value)+3) & ~3, b'\0'))
        return bytes(data) + b''.join(children)

    rows = json.loads(Path('tests/j614s-cpus.json').read_text())
    validate(rows)
    cpus = []
    for row in rows[:12 if lab else 8]:
        props = [(key, struct.pack('<I', row[field])) for key, field in
                 [('logical-cpu-id', 'logical'), ('cpu-id', 'cpu_id'), ('reg', 'reg')]]
        cpus.append(node('cpu%d' % row['logical'], props))
    return node('device-tree', children=[node('cpus', children=cpus), node('chosen')])


def machine(fd, disk, lab):
    vm = uni.Uc(uni.UC_ARCH_ARM64, uni.UC_MODE_ARM)
    vm.ctl_set_cpu_model(arm.UC_CPU_ARM64_A57)
    # EL1 AArch64 non sécurisé. Traduction par les tables construites par Mu.
    vm.cpr_write(3, 6, 1, 1, 0, 0x401)       # SCR_EL3.NS et RW
    vm.cpr_write(3, 4, 1, 1, 0, 1 << 31)     # HCR_EL2.RW
    vm.reg_write(arm.UC_ARM64_REG_CPACR_EL1, 3 << 20)
    # Seules les zones nécessaires sont allouées. Aucun accès physique.
    for address, length in [(RAM, 0x4000000), (END-0x10000000, 0x10000000),
                            (0x3e000000, 0x2000000), (FB, 0x1000000),
                            (DISK, len(disk)+4096), (0x300000000, 4096),
                            (GIC36[0], 0x10000), (GIC36[1], (12 if lab else 8)*0x20000),
                            (0xf30000000, 0x10000), (PCI, 0x100000), (UART, 4096)]:
        vm.mem_map(address, length)
    vm.mem_write(PCI, b'\xff'*0x100000)  # bus vide
    vm.mem_write(GIC36[0]+4, struct.pack('<I', 0x7a001f))
    vm.mem_write(UART+16, b'\x06')
    vm.mem_write(DISK, struct.pack('<8sQ', b'ASIRAMDK', len(disk)))
    vm.mem_write(DISK+4096, bytes(disk))
    vm.mem_write(BASE, fd)
    tree = adt(lab)
    vm.mem_write(ADT, tree)
    vm.mem_write(ARGS, struct.pack('<HH4x10QI4xQI', 3, 2, RAM, RAM, END-RAM,
                                  ARGS+0x4000, FB, 1, 10240, 2560, 1600, 32, 0, ADT, len(tree)))
    vm.reg_write(arm.UC_ARM64_REG_X0, ARGS)
    return vm


def live_tables(read, rsdp, expected, lab):
    root = read(rsdp, 36)
    require(root[:8] == b'RSD PTR ' and root[15] == 2 and
            struct.unpack_from('<I', root, 20)[0] == 36 and
            sum(root[:20]) % 256 == sum(root) % 256 == 0, 'RSDP')

    def sdt(address):
        size = struct.unpack_from('<I', read(address, 8), 4)[0]
        require(36 <= size <= 65536, 'taille SDT')
        data = bytes(read(address, size))
        require(sum(data) % 256 == 0, 'somme SDT')
        return data

    xsdt = sdt(struct.unpack_from('<Q', root, 24)[0])
    require(xsdt[:4] == b'XSDT' and len(xsdt) % 8 == 4, 'XSDT')
    seen = {}
    for address, in struct.iter_unpack('<Q', xsdt[36:]):
        table = sdt(address)
        sig = table[:4]
        if sig in (b'FACP', b'APIC', b'PPTT', b'GTDT'):
            require(sig not in seen, 'doublon ACPI')
            seen[sig] = table
    require(b'FACP' in seen and len(seen[b'FACP']) >= 148, 'FADT')
    dsdt = sdt(struct.unpack_from('<Q', seen[b'FACP'], 140)[0])
    seen[b'DSDT'] = dsdt
    require(dsdt[:4] == b'DSDT' and dsdt.count(b'ACPI0007') == (12 if lab else 8), 'DSDT')
    for sig, data in expected.items():
        require(seen.get(sig) == data, 'table active '+sig.decode())
    return {s.decode(): len(t) for s, t in seen.items()}


def run(fd, disk, expected, lab, out):
    vm = machine(fd, disk, lab)
    trace = bytearray()
    profile = 'j614s-lab' if lab else 'j313'
    print(profile, flush=True)

    def tx(cpu, access, addr, size, value, user):
        trace.append(value & 255)
        if trace.endswith((PASS+b'\r\n', FAIL+b'\r\n')) or len(trace) > 1024*1024:
            cpu.emu_stop()

    vm.hook_add(uni.UC_HOOK_MEM_WRITE, tx, begin=UART+32, end=UART+32)
    try:
        vm.emu_start(BASE, 0, timeout=30000000)
        require(trace.endswith((PASS if lab else FAIL)+b'\r\n'), 'réponse EFI inattendue')
        # Laisser le shell revenir à son invite après le retour de la sonde.
        vm.emu_start(vm.reg_read(arm.UC_ARM64_REG_PC), 0, timeout=500000)
    finally:
        (out/(profile+'.log')).write_bytes(trace)
    milestones = [b'Apple Silicon Project Mu Firmware', b'Loading DxeCore at',
                  b'ACPI LIVE: RSDP @', b'BootRamdiskHelperDxe: preloaded RAMDisk',
                  b'[Bds]Booting Internal UEFI Shell', b'6302D008-7F9B-4F30-87AC-60C9FEF5DA4E',
                  PASS if lab else FAIL]
    pos = 0
    for step in milestones:
        pos = trace.index(step, pos) + len(step)
    require(trace.count(PASS)+trace.count(FAIL) == 1, 'sonde répétée')
    require(vm.cpr_read(3, 0, 1, 0, 0) & 1 and vm.reg_read(arm.UC_ARM64_REG_TTBR0_EL1), 'MMU')
    roots = re.findall(rb'ACPI LIVE: RSDP @ 0x([0-9A-Fa-f]+)', trace)
    require(len(roots) == 1, 'adresse RSDP')
    sizes = live_tables(vm.mem_read, int(roots[0], 16), expected, lab)
    pixels = vm.mem_read(FB, 10240*1600)
    header = struct.pack('<2sIHHIIiiHH6I', b'BM', 54+len(pixels), 0, 0, 54, 40,
                         2560, -1600, 1, 32, 0, len(pixels), 0, 0, 0, 0)
    (out/(profile+'.bmp')).write_bytes(header + pixels)
    print(profile, sizes, milestones[-1].decode(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('mu', 'fd', 'j313', 't6040'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    fd = args.fd.read_bytes()
    require(hashlib.sha256(fd).hexdigest() == FD_HASH, 'FD Mu inconnu')
    out = Path(tempfile.mkdtemp(dir='build', prefix='mu-boot.'))
    print(out, flush=True)
    app = Path(subprocess.check_output(['sh', 'scripts/mu_probe.sh', args.mu], text=True).strip())
    disk = runpy.run_path('scripts/qemu-acpi.py')['media'](app.read_bytes(), COMMANDS)
    run(fd, disk, tables(args.j313, False), False, out)
    target = tables(args.t6040, True)
    run(variant(fd, target), disk, target, True, out)


if __name__ == '__main__':
    main()
