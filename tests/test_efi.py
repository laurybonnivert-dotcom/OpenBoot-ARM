"""Call only our fixed-base ARM64 EFI probe with a synthetic UEFI table fixture."""
import os
from pathlib import Path
import struct
import sys
import unittest
import uuid
import zlib

uc = Path('cache/uc-lab').resolve()
if not (uc / 'out/libunicorn.2.dylib').is_file():
    sys.exit('Run sh scripts/build-emulator.sh first')
os.environ['LIBUNICORN_PATH'] = str(uc / 'out')
sys.path.insert(0, str(uc))
import unicorn as uni
from unicorn import arm64_const as arm

IMAGE, J313, LAB = [Path(sys.argv.pop(1)) for _ in range(3)]
BASE, STACK, STOP = 0x1000000, 0x2000000, 0x3000000
ARENA = 1 << 32
CONFIG, ROOT, XSDT = 0x100, 0x200, 0x300
MADT, PPTT, GTDT = 0x1000, 0x2000, 0x3000
ERR = 1 << 63


def fix(buf, at, size, field):
    buf[at + field] = 0
    buf[at + field] = -sum(buf[at:at+size]) & 255


def tables(folder=LAB):
    data = bytearray(0x10000)
    struct.pack_into('<8sII', data, 0, b'IBI SYST', 0x2001f, 120)
    struct.pack_into('<QQ', data, 104, 2, ARENA + CONFIG)
    struct.pack_into('<I', data, 16, zlib.crc32(data[:120]))
    # Unrelated entry first to exercise GUID search.
    guid = uuid.UUID('8868e871-e4f1-11d3-bc22-0080c73c8881').bytes_le
    struct.pack_into('<16sQ', data, CONFIG+24, guid, ARENA+ROOT)
    struct.pack_into('<8sB6sBIIQ', data, ROOT, b'RSD PTR ', 0, b'OBLAB ', 2, 0, 36, ARENA+XSDT)
    fix(data, ROOT, 20, 8)
    fix(data, ROOT, 36, 32)
    struct.pack_into('<4sIB', data, XSDT, b'XSDT', 60, 1)
    struct.pack_into('<QQQ', data, XSDT+36, ARENA+GTDT, ARENA+MADT, ARENA+PPTT)
    fix(data, XSDT, 60, 9)
    for off, name in [(MADT, 'madt'), (PPTT, 'pptt'), (GTDT, 'gtdt')]:
        raw = (folder / (name + '.aml')).read_bytes()
        if len(raw) > 4096 or sum(raw) % 256:
            raise ValueError(name)
        data[off:off+len(raw)] = raw
    return data


class Uefi(unittest.TestCase):
    def test_volume(self):
        blob = IMAGE.with_name('diagnostic.fv').read_bytes()
        self.assertEqual(len(blob), 65536)
        self.assertEqual(blob[40:44], b'_FVH')
        self.assertEqual(struct.unpack_from('<Q', blob, 32)[0], len(blob))
        start = struct.unpack_from('<H', blob, 48)[0]
        self.assertEqual(sum(v for v, in struct.iter_unpack('<H', blob[:start])) % 65536, 0)
        files = []
        while start < len(blob) and blob[start:start+16] != b'\xff' * 16:
            size = int.from_bytes(blob[start+20:start+23], 'little')
            self.assertTrue(24 < size <= len(blob) - start)
            files.append((blob[start+18], blob[start:start+size]))
            start += (size+7) & ~7
        self.assertEqual([kind for kind, _ in files], [2, 2, 9])
        for table in ('madt', 'pptt', 'gtdt'):
            self.assertEqual(blob.count((LAB / (table+'.aml')).read_bytes()), 1)
        app = files[-1][1]
        self.assertEqual(str(uuid.UUID(bytes_le=app[:16])), '28ae7b5b-0391-4170-9baa-0b713519a364')
        self.assertEqual(app[27], 0x10)
        self.assertEqual(int.from_bytes(app[24:27], 'little'), len(app)-24)
        self.assertEqual(app[28:], IMAGE.read_bytes())

    def execute(self, data):
        # This harness accepts only the single RX section emitted by efi-probe.sh.
        image = IMAGE.read_bytes()
        self.assertEqual(image[:2], b'MZ')
        pe = struct.unpack_from('<I', image, 60)[0]
        self.assertEqual(struct.unpack_from('<4sHH', image, pe), (b'PE\0\0', 0xaa64, 1))
        opt = pe + 24
        self.assertEqual(struct.unpack_from('<H', image, opt)[0], 0x20b)
        self.assertEqual(struct.unpack_from('<H', image, opt+68)[0], 10)
        self.assertEqual(struct.unpack_from('<Q', image, opt+24)[0], BASE)
        entry = struct.unpack_from('<I', image, opt+16)[0]
        section = opt + struct.unpack_from('<H', image, pe+20)[0]
        name, size, rva, length, off = struct.unpack_from('<8sIIII', image, section)
        flags = struct.unpack_from('<I', image, section+36)[0]
        self.assertEqual((name.rstrip(b'\0'), rva, flags >> 29), (b'.text', 4096, 3))
        self.assertTrue(rva <= entry < rva+size and size <= length <= 4096 and off+length <= len(image))
        vm = uni.Uc(uni.UC_ARCH_ARM64, uni.UC_MODE_ARM)
        vm.mem_map(BASE+rva, 4096, uni.UC_PROT_READ | uni.UC_PROT_EXEC)
        vm.mem_write(BASE+rva, image[off:off+length])
        vm.mem_map(ARENA, len(data), uni.UC_PROT_READ)
        vm.mem_write(ARENA, bytes(data))
        vm.mem_map(STACK, 65536, uni.UC_PROT_READ | uni.UC_PROT_WRITE)
        vm.reg_write(arm.UC_ARM64_REG_SP, STACK+65536)
        vm.reg_write(arm.UC_ARM64_REG_LR, STOP)
        vm.reg_write(arm.UC_ARM64_REG_X0, 0)
        vm.reg_write(arm.UC_ARM64_REG_X1, ARENA)
        vm.emu_start(BASE+entry, STOP, count=100000)
        self.assertEqual(vm.reg_read(arm.UC_ARM64_REG_PC), STOP)
        return vm.reg_read(arm.UC_ARM64_REG_X0)

    def test_j614s(self):
        self.assertEqual(self.execute(tables()), 0)

    def test_j313_is_distinct(self):
        self.assertEqual(self.execute(tables(J313)), ERR | 25)

    def test_config(self):
        buf = tables()
        buf[CONFIG+24] ^= 1
        self.assertEqual(self.execute(buf), ERR | 14)
        buf = tables()
        buf[CONFIG:CONFIG+24] = buf[CONFIG+24:CONFIG+48]
        self.assertEqual(self.execute(buf), ERR | 33)

    def test_checksums(self):
        for off in (ROOT+8, ROOT+32, XSDT+9, MADT+9, GTDT+9, PPTT+9):
            buf = tables()
            buf[off] ^= 1
            self.assertEqual(self.execute(buf), ERR | (27 if off < XSDT else 33))

    def test_pointer_bounds(self):
        for addr in (MADT, ARENA-1, ARENA+65535, (1 << 64)-1, ARENA+GTDT):
            buf = tables()
            struct.pack_into('<Q', buf, XSDT+44, addr)
            fix(buf, XSDT, 60, 9)
            self.assertEqual(self.execute(buf), ERR | 33)

    def test_madt_semantics(self):
        for off, value, error in [(45, 0, 33), (44+80+8, 0, 25), (44+12, 0, 25),
                                  (44+8*80+68, 3, 25), (44+12*80+24+12, 1, 25)]:
            buf = tables()
            buf[MADT+off] = value
            fix(buf, MADT, struct.unpack_from('<I', buf, MADT+4)[0], 9)
            self.assertEqual(self.execute(buf), ERR | error)


if __name__ == '__main__':
    unittest.main()
