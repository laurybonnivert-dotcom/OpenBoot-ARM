"""Profil ACPI en RAM pour le seul FD de repli J313. Aucun fichier FD écrit."""
import hashlib
import lzma
from pathlib import Path
import struct
import uuid

FD_HASH = '05ff7b323099356e60f9b04de32220da1c26a482160a23814c45d01c6f70de8c'
LZMA_GUID = uuid.UUID('ee4e5898-3914-4259-9d6e-dc7bd79403cf').bytes_le
GIC42 = (0x5000000000, 0x5100000000, 0x5200000000)
GICC42 = 0x5400000000  # 0x5300000000 est réservé à la fenêtre ADT.
GIC36 = (0xf00000000, 0xf10000000, 0xf20000000)


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def checksum(table):
    data = bytearray(table)
    data[9] = 0
    data[9] = -sum(data) & 255
    return bytes(data)


def tables(folder, lab, *, high=False):
    require(not high or lab, "plan 42 bits réservé au laboratoire T6040")
    manifest = 't6040-acpi' if lab else 'acpi'
    pins = {k: v for v, k in (s.split() for s in
            Path('audit', manifest + '.sha256').read_text().splitlines())}
    result = {}
    for sig, name in zip((b'APIC', b'PPTT', b'GTDT'), ('madt.aml', 'pptt.aml', 'gtdt.aml')):
        data = (folder/name).read_bytes()
        require(hashlib.sha256(data).hexdigest() == pins[name], name)
        result[sig] = data
    if lab:
        # Valider les trois bases hautes avant toute conversion pour les anciens FD.
        m = bytearray(result[b'APIC'])
        start = 44 + 12 * 80
        for offset, old, new in zip((start+8, start+28, start+48),
                                    GIC42, GIC36):
            require(struct.unpack_from('<Q', m, offset)[0] == old, 'adresse GIC')
            if not high:
                struct.pack_into('<Q', m, offset, new)
        result[b'APIC'] = checksum(m)
    return result


def extend_dsdt(dsdt):
    """Étendre le dernier Device (CLU1) de la DSDT épinglée, sans déplacer le code AML."""
    require(len(dsdt) == 0x6a0 and dsdt[:4] == b'DSDT' and not sum(dsdt) % 256, 'DSDT')
    third = bytearray(dsdt[-186:])
    require(third.startswith(b'\x5b\x82H\x0bCLU1') and third.count(b'ACPI0007') == 4, 'CLU1')
    third[7] = ord('2')
    third[third.index(b'_UID') + 5] = 3
    for i in range(4, 8):
        offset = third.index(b'CPU%d' % i)
        uid = third.index(b'_UID', offset) + 5
        require(third[uid-1:uid+1] == bytes((10, i)), 'UID AML')
        third[offset+3] = b'89AB'[i-4]
        third[uid] = i+4
    buf = bytearray(dsdt)
    # PkgLength sur deux octets, inclus dans la longueur de chaque parent.
    for name in (b'_SB_', b'SOC_'):
        pos = buf.index(name, 36) - 2
        n = (buf[pos] & 15) + 16 * buf[pos+1]
        require(buf[pos] >> 6 == 1 and pos+n == len(buf), 'portée AML')
        n += len(third)
        buf[pos:pos+2] = bytes((0x40 | n % 16, n // 16))
    buf.extend(third)
    struct.pack_into('<I', buf, 4, len(buf))
    return checksum(buf)


def raw(data):
    return (len(data)+4).to_bytes(3, 'little') + b'\x19' + data


def ffs(header, payload):
    h = bytearray(header)
    require(len(h) == 24 and h[17] == 0xaa and h[19] == 0 and h[23] == 0xf8, 'FFS')
    h[20:23] = (len(payload)+24).to_bytes(3, 'little')
    h[16] = 0
    h[16] = -(sum(h[:23])-h[17]) & 255
    return bytes(h) + payload


def variant(fd, target):
    """Reconstruire uniquement les données ACPI dans le volume interne LZMA."""
    require(hashlib.sha256(fd).hexdigest() == FD_HASH, 'FD Mu inconnu')
    outer = 0x16000
    require(fd[outer+28:outer+44] == LZMA_GUID, 'section guidée')
    size = int.from_bytes(fd[outer+20:outer+23], 'little')
    stream = fd[outer+48:outer+size]
    fv = bytearray(lzma.decompress(stream, format=lzma.FORMAT_ALONE))
    require(len(fv) == 0xe6af88 and fv[48:52] == b'_FVH', 'FV interne')
    # Positions fixes propres à ce SHA. Conserver DBG2 et MCFG intacts.
    dev, dsdt, cpu, timer = 0x1d2408, 0x1d24c8, 0x1d2b68, 0x1d2f70
    target[b'DSDT'] = extend_dsdt(fv[dsdt:cpu])
    device = ffs(fv[dev:dev+24], fv[dev+24:dsdt-4] + raw(target[b'DSDT']))
    cores = ffs(fv[cpu:cpu+24], raw(target[b'APIC']) + raw(target[b'PPTT']))
    files = device.ljust((len(device)+7) & ~7, b'\xff') + cores
    files = files.ljust((len(files)+7) & ~7, b'\xff')
    # Décaler la suite d'une page entière et garder tous les alignements.
    padding = timer-dev + 4096 - len(files)
    require(padding >= 24 and padding % 8 == 0, 'taille PAD')
    pad = ffs(bytes(17)+b'\xaa\xf0\0\0\0\0\xf8', b'\xff'*(padding-24))
    fv[dev:timer] = files + pad
    struct.pack_into('<I', fv, 4, (len(fv)-4) | (0x17 << 24))
    struct.pack_into('<Q', fv, 40, len(fv)-8)
    struct.pack_into('<I', fv, 64, (len(fv)-8)//64)
    struct.pack_into('<H', fv, 58, 0)
    struct.pack_into('<H', fv, 58, -sum(struct.unpack_from('<36H', fv, 8)) & 65535)
    compressed = lzma.compress(fv, format=lzma.FORMAT_ALONE, preset=5)
    compressed = compressed[:5] + struct.pack('<Q', len(fv)) + compressed[13:]
    require(lzma.decompress(compressed, format=lzma.FORMAT_ALONE) == fv, 'LZMA')
    section = (len(compressed)+24).to_bytes(3, 'little') + fd[outer+27:outer+48] + compressed
    file = ffs(fd[outer:outer+24], section)
    require(len(file) <= len(fd)-outer and fd[outer+size:].strip(b'\xff') == b'', 'fin FD')
    return fd[:outer] + file.ljust(len(fd)-outer, b'\xff')
