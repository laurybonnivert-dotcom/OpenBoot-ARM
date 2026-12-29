"""Contrôles du disque virtuel sans Mu, Windows ni périphérique hôte."""
import hashlib
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid
import zlib

sys.path.insert(0, 'scripts')
import winpe_keys as k
from mu_media import BCD, BOOT, SDI, WIM, LIMIT, alias, entry_point, esp, fat32, winpe


def application():
    image = bytearray(1024)
    image[:2] = b'MZ'
    struct.pack_into('<I', image, 60, 64)
    struct.pack_into('<4sHH12xH', image, 64, b'PE\0\0', 0xaa64, 1, 240)
    struct.pack_into('<H14xI36xI8xH', image, 88, 0x20b, 4096, 8192, 10)
    struct.pack_into('<III12xI', image, 88+240+12, 4096, 512, 512, 0x60000020)
    image[512:516] = b'\xc0\x03\x5f\xd6'
    return image


class Media(unittest.TestCase):
    def test_application(self):
        image = application()
        self.assertEqual(entry_point(image), (4096, image[512:516]))
        for pos, value in [(68, 0x8664), (88+68, 16), (88+16, 4097), (88+240+38, 0x4000)]:
            bad = image.copy()
            struct.pack_into('<H', bad, pos, value)
            self.assertRaises(ValueError, entry_point, bad)
        self.assertRaises(ValueError, entry_point, image[:-1])

    def test_source(self):
        with tempfile.TemporaryDirectory(dir='build') as folder:
            root = Path(folder)
            files = {BOOT: application(), BCD: b'regf', SDI: b'$SDI0001', WIM: b'MSWIM\0\0\0'}
            for name, content in files.items():
                self.assertRaises(ValueError, winpe, root)
                path = root/name.lower()
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            self.assertEqual(winpe(root), files)
            (root/'link').symlink_to(root.parent.resolve())
            self.assertRaises(ValueError, winpe, root)
            (root/'link').unlink()
            path.write_bytes(b'wrong')
            self.assertRaises(ValueError, winpe, root)

    def test_bounds(self):
        for size in (0, 64 << 20, LIMIT+4096):
            self.assertRaises(ValueError, fat32, {}, size)
        for files in ({'../A': b''}, {'A': b'', 'a': b''}, {'A': b'', 'a/B': b''}):
            self.assertRaises(ValueError, fat32, files)

    def test_alias(self):
        a, records = alias('BOOTAA64.EFI.MUI', set())
        b, _ = alias('BOOTAA64.EFI.MUI2', {a})
        self.assertNotEqual(a, b)
        self.assertEqual((records[0], records[32]), (0x42, 1))
        self.assertEqual(records[13], records[45])
        name = b''.join(records[i+1:i+11]+records[i+14:i+26]+records[i+28:i+32]
                        for i in (32, 0))
        self.assertEqual(name.decode('utf-16le').split('\0')[0], 'BOOTAA64.EFI.MUI')

    def test_fat(self):
        data = bytes(range(251))*8400
        vol = fat32({'TEST.WIM': data}, 260 << 20)
        size = struct.unpack_from('<I', vol, 36)[0]*512
        start = 32*512
        self.assertEqual(vol[start:start+size], vol[start+size:start+2*size])
        self.assertEqual(vol[:1024], vol[3072:4096])
        root = start+2*size
        self.assertEqual(vol[root:root+11], b'TEST    WIM')
        cluster, length = struct.unpack_from('<HI', vol, root+26)
        self.assertEqual(length, len(data))
        for off in range(0, length, 4096):
            self.assertEqual(cluster, 3+off//4096)
            pos = root+(cluster-2)*4096
            block = data[off:off+4096]
            self.assertEqual(vol[pos:pos+len(block)], block)
            cluster, = struct.unpack_from('<I', vol, start+4*cluster)
        self.assertEqual(cluster, 0x0fffffff)
        free, nxt = struct.unpack_from('<II', vol, 512+488)
        self.assertEqual(nxt, 3+(length+4095)//4096)
        self.assertEqual(free+nxt-2, (len(vol)-root)//4096)

    def test_gpt(self):
        vol = bytearray(4096)
        vol[82:90] = b'FAT32   '
        disk = esp(vol)
        last = len(disk)//512-1
        self.assertEqual(disk[450], 0xee)
        self.assertEqual(disk[510:512], b'\x55\xaa')
        for here, other, array in [(1, last, 2), (last, 1, last-32)]:
            header = disk[here*512:here*512+92]
            self.assertEqual(header[:8], b'EFI PART')
            self.assertEqual(struct.unpack_from('<QQ', header, 24), (here, other))
            self.assertEqual(struct.unpack_from('<Q', header, 72)[0], array)
            crc, = struct.unpack_from('<I', header, 16)
            header[16:20] = bytes(4)
            self.assertEqual(zlib.crc32(header), crc)
            entries = disk[array*512:(array+32)*512]
            self.assertEqual(zlib.crc32(entries), struct.unpack_from('<I', header, 88)[0])
            self.assertEqual(str(uuid.UUID(bytes_le=bytes(entries[:16]))),
                             'c12a7328-f81f-11d2-ba4b-00a0c93ec93b')
            self.assertEqual(struct.unpack_from('<QQ', entries, 32), (2048, 2055))
        for sector in (2048, 2054):
            self.assertEqual(struct.unpack_from('<I', disk, sector*512+28)[0], 2048)


class KeyboardImage(unittest.TestCase):
    data = b'image factice'
    digest = hashlib.sha256(data).hexdigest()

    def test_unknown_image(self):
        with patch.object(k.tempfile, 'TemporaryDirectory') as folder:
            with self.assertRaisesRegex(ValueError, 'WIM de départ'):
                k.with_keys(self.data+b'!', self.digest)
            folder.assert_not_called()

    def test_unknown_startnet(self):
        with patch.object(k.subprocess, 'check_output', return_value=b'autre commande') as read, \
                patch.object(k, 'compile_probe') as build:
            with self.assertRaisesRegex(ValueError, 'startnet'):
                k.with_keys(self.data, self.digest)
            build.assert_not_called()
            self.assertFalse(read.call_args.kwargs['cwd'].exists())

    def test_verify_copy(self):
        def update(args, *, cwd, input, **kwargs):
            self.assertEqual(args[2], 'copy.wim')
            self.assertEqual((cwd/'copy.wim').read_bytes(), self.data)
            self.assertEqual((cwd/'startnet.cmd').read_bytes(), k.SCRIPT)
            self.assertEqual(k.SCRIPT.splitlines()[0], b'wpeinit')
            self.assertNotIn(b'ver', k.SCRIPT.lower())
            (cwd/'copy.wim').write_bytes(b'copie')

        for probe in (b'sonde', b'autre'):
            with patch.object(k, 'compile_probe', return_value=b'sonde'), \
                    patch.object(k.subprocess, 'run', side_effect=update), \
                    patch.object(k.subprocess, 'check_output', side_effect=[k.ORIGINAL, k.SCRIPT, probe]) as read:
                if probe == b'sonde':
                    self.assertEqual(k.with_keys(self.data, self.digest), b'copie')
                else:
                    with self.assertRaisesRegex(ValueError, 'incomplète'):
                        k.with_keys(self.data, self.digest)
                self.assertFalse(read.call_args.kwargs['cwd'].exists())


if __name__ == '__main__':
    unittest.main()
