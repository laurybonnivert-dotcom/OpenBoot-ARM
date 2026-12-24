"""Repli du banc exclusivement en RAM, avant la première instruction de Mu."""
import hashlib
import lzma
import struct

from mu_boot import BASE, require
from mu_console import FD_UART
from mu_volume import GIC42, GICC42, LZMA_GUID, checksum, ffs, tables


FD_UART42 = '9bb7882e94bd9cad34341a310a77ed4e9f18e0aa678252a3b2e40b90b8793c55'


def verify_native(vm, fd, folder):
    require(hashlib.sha256(fd).hexdigest() == FD_UART42 and vm.mem_read(BASE, len(fd)) == fd,
            'FD natif différent en RAM')
    outer = 0x16000
    size = int.from_bytes(fd[outer+20:outer+23], 'little')
    require(fd[outer+28:outer+44] == LZMA_GUID, 'volume 42 bits inattendu')
    fv = lzma.decompress(fd[outer+48:outer+size], format=lzma.FORMAT_ALONE)
    madt = bytearray(tables(folder, True, high=True)[b'APIC'])
    madt[9] = 0  # La somme est calculée lors de l’installation.
    require(fv.count(madt) == 1, 'MADT native absente ou répétée')
    print('Mu 42 bits natif, FD intact en RAM, MADT embarquée vérifiée', flush=True)


def relocate_lab(vm, folder, length):
    fd = bytes(vm.mem_read(BASE, length))
    require(hashlib.sha256(fd).hexdigest() == FD_UART, 'FD UART inconnu')
    outer = 0x16000
    size = int.from_bytes(fd[outer+20:outer+23], 'little')
    require(fd[outer+28:outer+44] == LZMA_GUID and not fd[outer+size:].strip(b'\xff'),
            'volume UART inattendu')
    fv = bytearray(lzma.decompress(fd[outer+48:outer+size], format=lzma.FORMAT_ALONE))
    require(len(fv) == 0xe75208 and fv[48:52] == b'_FVH', 'taille FV UART')
    # La MADT embarquée a une somme nulle avant installation par DXE.
    madt = 0x1d9c44
    old = tables(folder, True)[b'APIC']
    new = tables(folder, True, high=True)[b'APIC']
    require(checksum(fv[madt:madt+len(old)]) == old, 'MADT UART')
    fv[madt:madt+len(old)] = new
    fv[madt+9] = 0

    # Les sites MOVZ et MOVK de PrePi et ArmGicDxe sont propres à ce SHA.
    # Conserver les décalages de registre, y compris GICC_EOIR à +0x10.
    pre = bytearray(fd[:outer])
    dist, redist, its = GIC42

    def move(data, pos, addr, keep=False):
        ins = struct.unpack_from('<I', data, pos)[0]
        op = 0xf2c00000 if keep else 0xd2c00000
        require(ins & ~31 == op | (15 << 5), f'adresse Mu à {pos:#x}')
        struct.pack_into('<I', data, pos, op | ((addr >> 32) << 5) | (ins & 31))

    move(pre, 0xb168, dist)
    move(pre, 0xb1cc, redist, True)
    move(pre, 0xb1ec, its, True)
    for pos in (0xb5ad4, 0xb5b44, 0xb5c88, 0xb5cd0, 0xb5f64, 0xb5ffc, 0xb60a8, 0xb6138,
                0xb692c, 0xb6950, 0xb6a78, 0xb6bc8, 0xb6d84, 0xb6dcc, 0xb6e60, 0xb6e8c, 0xb6e9c):
        move(fv, pos, dist)
    for pos in (0xb5a64, 0xb6998, 0xb6dd4, 0xb6f38):
        move(fv, pos, dist, True)
    move(fv, 0xb6aa4, redist, True)
    for pos in (0xb5ba8, 0xb5c20, 0xb5da0, 0xb6954, 0xb6970, 0xb6bc0):
        move(fv, pos, GICC42, True)
    for data, pos, value in [(pre, 0xb1c0, 0x1000), (pre, 0xb1dc, 0x2000),
                             (fv, 0xb6aa0, 0x1000)] + [
            (fv, p, 0x3000) for p in (0xb5ba4, 0xb5c14, 0xb5d9c, 0xb694c, 0xb6964, 0xb6bb8)]:
        ins = struct.unpack_from('<I', data, pos)[0]
        require(ins & ~31 == (0xf2a00000 if pos == 0xb5ba4 else 0xd2a00000) | (value << 5),
                f'partie basse à {pos:#x}')
        struct.pack_into('<I', data, pos, ins & ~(value << 5))

    packed = lzma.compress(fv, format=lzma.FORMAT_ALONE, preset=5)
    packed = packed[:5] + struct.pack('<Q', len(fv)) + packed[13:]
    require(lzma.decompress(packed, format=lzma.FORMAT_ALONE) == fv, 'volume 42 bits')
    section = (len(packed)+24).to_bytes(3, 'little') + fd[outer+27:outer+48] + packed
    file = ffs(fd[outer:outer+24], section)
    require(len(file) <= length-outer, 'volume trop long')
    vm.mem_write(BASE, bytes(pre)+file.ljust(length-outer, b'\xff'))
