"""Volume FAT32 en RAM pour le banc Mu. Aucun montage ni accès à un disque brut."""
from pathlib import Path
import re
import struct

from mu_volume import require

BOOT = 'EFI/BOOT/BOOTAA64.EFI'
BCD = 'EFI/MICROSOFT/BOOT/BCD'
WIM = 'SOURCES/BOOT.WIM'
SDI = 'BOOT/BOOT.SDI'
SECTOR, CLUSTER, RESERVED = 512, 4096, 32
LIMIT = (1 << 30) - 4096  # J313GuestLayout, page ASIRAMDK comprise


def entry_point(data):
    require(len(data) >= 64 and data[:2] == b'MZ', 'signature DOS')
    pe, = struct.unpack_from('<I', data, 60)
    require(64 <= pe <= len(data)-136 and data[pe:pe+6] == b'PE\0\0\x64\xaa',
            'image ARM64 requise')
    count, = struct.unpack_from('<H', data, pe+6)
    size, = struct.unpack_from('<H', data, pe+20)
    opt = pe+24
    require(size >= 112 and opt+size+40*count <= len(data) and
            struct.unpack_from('<H', data, opt)[0] == 0x20b and
            struct.unpack_from('<H', data, opt+68)[0] == 10, 'application EFI PE32+')
    rva, = struct.unpack_from('<I', data, opt+16)
    image_size, = struct.unpack_from('<I', data, opt+56)
    for i in range(count):
        start = opt+size+40*i
        va, raw, offset = struct.unpack_from('<III', data, start+12)
        flags, = struct.unpack_from('<I', data, start+36)
        if va <= rva < va+raw and flags & 0x20000000:
            require(rva and rva % 4 == 0 and rva+4 <= min(image_size, va+raw)
                    and offset+raw <= len(data), 'entrée hors image')
            pos = offset+rva-va
            return rva, bytes(data[pos:pos+4])
    raise ValueError('entrée EFI non exécutable')


def winpe(root):
    """Prendre le contenu du dossier Media de copype, hors images d'installation."""
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), 'dossier Media requis')
    files = {}
    total = 0
    for path in sorted(root.rglob('*')):
        require(not path.is_symlink(), 'lien dans le média')
        if path.is_dir():
            continue
        name = path.relative_to(root).as_posix().upper()
        require(path.is_file() and name not in files and name != 'STARTUP.NSH',
                'entrée de média ambiguë')
        total += path.stat().st_size
        require(total < LIMIT, 'média trop grand pour Mu')
        files[name] = path.read_bytes()
    require(all(files.get(name) for name in (BOOT, BCD, WIM, SDI)), 'média WinPE incomplet')
    entry_point(files[BOOT])
    require(files[BCD].startswith(b'regf') and files[SDI].startswith(b'$SDI0001') and
            files[WIM].startswith(b'MSWIM\0\0\0'), 'signature BCD, SDI ou WIM')
    return files


def alias(name, used):
    base, dot, ext = name.rpartition('.')
    if not dot:
        base, ext = ext, ''
    if '.' not in base and len(base) <= 8 and len(ext) <= 3:
        return (base.ljust(8)+ext.ljust(3)).encode(), b''
    for index in range(1, 100000):
        tail = '~'+str(index)
        stem = base.replace('.', '')[:8-len(tail)]+tail
        short = (stem.ljust(8)+ext[:3].ljust(3)).encode()
        if short not in used:
            break
    else:
        raise ValueError('alias FAT épuisés')
    checksum = 0
    for c in short:
        checksum = (((checksum >> 1) | (checksum << 7))+c) & 255
    data = name.encode('utf-16le')
    if len(data) % 26:
        data += b'\0\0'
        data += b'\xff'*(-len(data) % 26)
    records = bytearray()
    for pos in reversed(range(0, len(data), 26)):
        seq = pos//26+1 | (0x40 if pos+26 == len(data) else 0)
        part = data[pos:pos+26]
        records.extend(struct.pack('<B10sBBB12sH4s', seq, part[:10], 15, 0, checksum,
                                   part[10:22], 0, part[22:]))
    return short, records


def record(short, first, length=None):
    return struct.pack('<11sB8xH4xHI', short, 16 if length is None else 32, first >> 16,
                       first & 65535, length or 0)


def fat32(files, size=512 << 20):
    """FAT32 sans partition, deux FAT et copie de secours du secteur de démarrage."""
    require(0 < size <= LIMIT and size % CLUSTER == 0, 'taille du disque')
    sectors = size//SECTOR
    # Une entrée par grappe potentielle, y compris les deux entrées réservées.
    fat_sectors = ((size//CLUSTER+2)*4+SECTOR-1)//SECTOR
    data_start = (RESERVED+2*fat_sectors)*SECTOR
    capacity = (size-data_start)//CLUSTER
    require(capacity >= 65525, 'volume trop petit pour FAT32')
    root = {}
    for path, data in files.items():
        parts = path.upper().split('/')
        require(len(parts) <= 16 and all(re.fullmatch(r'[A-Z0-9_-][A-Z0-9._-]{0,254}', p)
                and not p.endswith('.') for p in parts), 'nom FAT invalide')
        node = root
        for part in parts[:-1]:
            node = node.setdefault(part, {})
            require(isinstance(node, dict), 'conflit de répertoire')
        require(parts[-1] not in node, 'nom FAT en double')
        node[parts[-1]] = data

    fat = bytearray(fat_sectors*SECTOR)
    struct.pack_into('<II', fat, 0, 0x0ffffff8, 0xffffffff)
    cursor = 2
    payloads = []

    def store(data):
        nonlocal cursor
        if not data:
            return 0
        first = cursor
        cursor += (len(data)+CLUSTER-1)//CLUSTER
        require(cursor <= capacity+2, 'volume FAT32 plein')
        for cluster in range(first, cursor):
            struct.pack_into('<I', fat, 4*cluster, cluster+1 if cluster+1 < cursor else 0x0fffffff)
        payloads.append((data_start+(first-2)*CLUSTER, data))
        return first

    def directory(node, parent):
        used, names = set(), []
        for name in sorted(node):
            short, long = alias(name, used)
            require(short not in used, 'alias FAT en double')
            used.add(short)
            names.append((name, short, long))
        pos = 64 if parent else 0
        data = bytearray(pos+sum(32+len(long) for _, _, long in names)+32)
        first = store(data)
        if parent:
            data[:64] = record(b'.          ', first)+record(b'..         ', 0 if parent == 2 else parent)
        for name, short, long in names:
            content = node[name]
            if isinstance(content, dict):
                item = record(short, directory(content, first))
            else:
                item = record(short, store(content), len(content))
            data[pos:pos+len(long)+32] = long+item
            pos += len(long)+32
        return first

    require(directory(root, 0) == 2, 'racine FAT32')
    disk = bytearray(size)
    disk[:11] = b'\xeb\x58\x90OPENBOOT'
    struct.pack_into('<HBHBHHBHHHIIIHHIHH', disk, 11, SECTOR, CLUSTER//SECTOR, RESERVED,
                     2, 0, 0, 0xf8, 0, 63, 255, 0, sectors, fat_sectors, 0, 0, 2, 1, 6)
    struct.pack_into('<BBBI11s8s', disk, 64, 0x80, 0, 0x29, 1, b'NO NAME    ', b'FAT32   ')
    disk[510:512] = b'\x55\xaa'
    disk[512:516] = b'RRaA'
    struct.pack_into('<4sII12xI', disk, 512+484, b'rrAa', capacity+2-cursor,
                     cursor if cursor < capacity+2 else 0xffffffff, 0xaa550000)
    disk[6*SECTOR:8*SECTOR] = disk[:2*SECTOR]
    for pos in (RESERVED*SECTOR, RESERVED*SECTOR+len(fat)):
        disk[pos:pos+len(fat)] = fat
    for pos, data in payloads:
        disk[pos:pos+len(data)] = data
    return disk


def esp(volume):
    """Entourer le volume en mémoire d’une GPT primaire et de sa copie."""
    import uuid
    import zlib

    start = 2048
    require(len(volume) % SECTOR == 0 and volume[82:90] == b'FAT32   ', 'volume FAT32 attendu')
    count = len(volume)//SECTOR
    last = count+2*start-1
    require((last+1)*SECTOR <= LIMIT, 'GPT hors fenêtre ASIRAMDK')
    disk = bytearray((last+1)*SECTOR)
    struct.pack_into('<B3sB3sII', disk, 446, 0, b'\0\2\0', 0xee, b'\xff'*3, 1, last)
    disk[510:512] = b'\x55\xaa'
    disk[start*SECTOR:(start+count)*SECTOR] = volume
    for sector in (start, start+6):
        struct.pack_into('<I', disk, SECTOR*sector+28, start)

    entries = bytearray(128*128)
    system = uuid.UUID('c12a7328-f81f-11d2-ba4b-00a0c93ec93b')
    part = uuid.uuid5(uuid.NAMESPACE_URL, 'urn:openboot:lab:esp')
    guid = uuid.uuid5(uuid.NAMESPACE_URL, 'urn:openboot:lab:disk')
    struct.pack_into('<16s16sQQQ72s', entries, 0, system.bytes_le, part.bytes_le,
                     start, start+count-1, 0, 'OpenBoot PE'.encode('utf-16le'))
    for here, other, array in [(1, last, 2), (last, 1, last-32)]:
        header = bytearray(92)
        struct.pack_into('<8sIIIIQQQQ16sQIII', header, 0, b'EFI PART', 0x10000, 92, 0, 0,
                         here, other, 34, last-33, guid.bytes_le, array, 128, 128, zlib.crc32(entries))
        struct.pack_into('<I', header, 16, zlib.crc32(header))
        disk[here*SECTOR:here*SECTOR+92] = header
        disk[array*SECTOR:array*SECTOR+len(entries)] = entries
    return disk
