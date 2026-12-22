"""Run an ephemeral TCG guest. No networking, host drives, host NVRAM or shared folders."""
import bz2
import hashlib
import re
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile
import time

QEMU = Path('cache/qemu-lab/current/out/qemu-system-aarch64')
BIOS = Path('cache/qemu-lab/current/qemu-11.2.0/pc-bios/edk2-aarch64-code.fd.bz2')
VARS = BIOS.with_name('edk2-aarch64-vars.fd.bz2')
VARS_HASH = 'b3b855c5a80310168051164986855692d1bdb06e67619856177965cd87c6774f'
BIOS_HASH = '67b319d14dc0d20333950b22df5732c8f1a5d39de22208783341be2f9052d3c0'
LLVM = Path('cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin')


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def samples(folder):
    pins = {f: h for h, f in (s.split() for s in Path('audit/t6040-acpi.sha256').read_text().splitlines())}
    src = []
    for i, name in enumerate(('madt.aml', 'pptt.aml', 'gtdt.aml')):
        buf = bytearray((folder/name).read_bytes())
        require(hashlib.sha256(buf).hexdigest() == pins[name], name)
        # Never publish a competing MADT, PPTT or GTDT on the virt machine.
        buf[:4] = f'OEM{i}'.encode()
        buf[9] = 0
        buf[9] = -sum(buf) & 255
        src.append('static UINT8 data%d[] = {%s};' % (i, ','.join(map(str, buf))))
    src.append('static struct {UINT8 *payload; UINTN length;} samples[] = {')
    src.extend('{data%d, sizeof(data%d)},' % (i, i) for i in range(3))
    return '\n'.join(src + ['};', ''])


def media(app, startup=None):
    """Unpartitioned FAT16 byte array. Optional shell test in place of removable-media boot."""
    require(0 < len(app) <= 1024*1024, 'application size')
    image = bytearray(16384 * 512)
    image[:11] = b'\xeb\x3c\x90OPENBOOT'
    struct.pack_into('<HBHBHHBHHHII', image, 11, 512, 1, 1, 2, 512, 16384,
                     0xf8, 64, 32, 64, 0, 0)
    struct.pack_into('<BBBI11s8s', image, 36, 0x80, 0, 0x29, 1, b'OBLAB      ', b'FAT16   ')
    image[510:512] = b'\x55\xaa'
    n = (len(app) + 511) // 512
    chain = [0xfff8, 0xffff, 0xffff, 0xffff, *range(5, 4+n), 0xffff]
    for sector in (1, 65):
        struct.pack_into('<%dH' % len(chain), image, sector*512, *chain)

    def entry(sector, index, name, cluster, length=0):
        struct.pack_into('<11sB14xHI', image, sector*512 + 32*index, name.ljust(11, b' '),
                         0x20 if length else 0x10, cluster, length)

    entry(129, 0, b'EFI', 2)
    for sector, cluster, parent in ((161, 2, 0), (162, 3, 2)):
        entry(sector, 0, b'.', cluster)
        entry(sector, 1, b'..', parent)
    entry(161, 2, b'BOOT', 3)
    entry(162, 2, b'BOOTAA64EFI', 4, len(app))
    image[163*512:163*512+len(app)] = app
    if startup is not None:
        require(0 < len(startup) <= 512, 'startup.nsh size')
        entry(162, 2, b'OBPROBE EFI', 4, len(app))
        entry(129, 1, b'STARTUP NSH', 4+n, len(startup))
        for sector in (1, 65):
            struct.pack_into('<H', image, sector*512 + 2*(4+n), 0xffff)
        pos = (163+n)*512
        image[pos:pos+len(startup)] = startup
    return image


def build(tree, folder, out):
    inc = tree/'MU_BASECORE/MdePkg/Include'
    (out/'samples.h').write_text(samples(folder))
    objects = []
    for unit in ('vm_acpi', 'topology', 'affinity', 'irouter'):
        obj = out / (unit + '.obj')
        sp.run(['clang', '--target=aarch64-pc-windows-msvc', '-ffreestanding', '-fshort-wchar',
                '-O2', '-Wall', '-Werror', '-mgeneral-regs-only', '-fno-stack-protector',
                '-I', inc, '-I', inc/'AArch64', '-I', out, '-c', f'port/{unit}.c',
                '-o', obj], check=True)
        objects.append(obj)
    sp.run([LLVM/'rust-lld', '-flavor', 'link', '/machine:arm64', '/subsystem:efi_application',
            '/entry:EfiMain', '/base:0x48000000', '/nodefaultlib', '/timestamp:0', '/out:'+str(out/'guest.efi'),
            *objects], check=True)
    (out/'fat.img').write_bytes(media((out/'guest.efi').read_bytes()))


def verify_events(events, scenario):
    require(scenario in ('marked', 'partial', 'control'), 'unknown scenario')
    if scenario == 'control':
        # BdsDxe can retry the removable-media fallback after EFI_UNSUPPORTED.
        require(events and len(events) % 2 == 0 and
                events == [b'START', b'REFUSED'] * (len(events)//2), 'unexpected control trace')
    else:
        sequence = ([b'TRANSLATED'] if scenario == 'marked' else []) + [b'VERIFIED'] * 2
        sequence.append(b'INTERRUPTED' if scenario == 'partial' else b'VERIFIED')
        require(events == [b'START', *sequence, b'RESTORED'], 'unexpected publication trace')


def verify_services(diagnostics, scenario):
    # Regression profile of this pinned EDK2 build. A change requires a new audit.
    expected = [] if scenario == 'control' else [b'RNG_OK', b'TCG_ABSENT', b'MP_ABSENT']
    require(diagnostics == expected, 'UEFI services differ from the measured profile')


def run(out, scratch, scenario):
    log = out/(scenario+'.log')
    machine = 'virt,gic-version=3,acpi=on'
    if scenario != 'control':
        machine += ',x-oem-id=OBTEST'
    if scenario == 'partial':
        machine += ',x-oem-table-id=ROLLBACK'
    variables = bz2.decompress(VARS.read_bytes())
    require(hashlib.sha256(variables).hexdigest() == VARS_HASH, 'EDK2 variable template')
    varfile = scratch/'variables.fd'
    varfile.write_bytes(variables)
    cpus = '12,sockets=1,clusters=3,cores=4,threads=1' if scenario == 'marked' else '2'
    cmd = [QEMU, '-machine', machine, '-accel', 'tcg', '-cpu', 'max', '-smp', cpus,
           '-m', '512M', '-nodefaults', '-no-user-config', '-display', 'none',
           '-monitor', 'none', '-serial', 'stdio', '-nic', 'none', '-no-reboot',
           '-drive', 'if=pflash,unit=0,format=raw,readonly=on,file='+str(scratch/'edk2.fd'),
           '-drive', 'if=pflash,unit=1,format=raw,file='+str(varfile),
           '-drive', 'if=none,id=lab,format=raw,readonly=on,file=' +
           str(out/'fat.img'), '-device', 'virtio-blk-device,drive=lab']
    if scenario == 'marked':
        cmd += ['-object', 'rng-builtin,id=entropy', '-device', 'virtio-rng-device,rng=entropy']
    with log.open('xb') as f:
        proc = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=f, stderr=sp.STDOUT)
        try:
            end = time.monotonic() + 90
            while proc.poll() is None and time.monotonic() < end:
                data = log.read_bytes()
                if any(b'OBVM ' + marker in data for marker in
                       (b'RESTORED', b'REFUSED', b'FAIL', b'NO_PROTOCOL')):
                    break
                time.sleep(0.2)
            require(proc.poll() is None, 'QEMU exited early: ' + str(log))
            require(time.monotonic() < end, 'QEMU timeout: ' + str(log))
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(5)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    events = re.findall(rb'OBVM ([A-Z_]+)', log.read_bytes())
    diagnostics = re.findall(rb'OBDIAG ([A-Z_]+)', log.read_bytes())
    print(log, events, diagnostics, flush=True)
    verify_events(events, scenario)
    verify_services(diagnostics, scenario)


def main(tree, folder):
    out = Path(tempfile.mkdtemp(dir='build', prefix='qemu.'))
    print(out, flush=True)
    build(tree, folder, out)
    firmware = bz2.decompress(BIOS.read_bytes())
    require(hashlib.sha256(firmware).hexdigest() == BIOS_HASH, 'EDK2 image')
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        scratch = Path(tmp)
        (scratch/'edk2.fd').write_bytes(firmware)
        for scenario in ('marked', 'partial', 'control'):
            run(out, scratch, scenario)


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
