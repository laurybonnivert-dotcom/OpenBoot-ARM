"""Small offline regression tests for the EFI medium and serial result checks."""
import runpy
import struct
import unittest

lab = runpy.run_path('scripts/qemu-acpi.py')
media, verify = lab['media'], lab['verify_events']


class VmHarness(unittest.TestCase):
    def test_service_profile(self):
        check = lab['verify_services']
        expected = [b'RNG_OK', b'TCG_ABSENT', b'MP_ABSENT']
        for scenario in ('marked', 'partial'):
            check(expected, scenario)
            for trace in ([], expected[1:], [b'RNG_ERROR', *expected[1:]],
                          [b'RNG_OK', b'TCG_ERROR', b'MP_ABSENT'], expected + [b'MP_OK']):
                with self.assertRaises(ValueError):
                    check(trace, scenario)

    def test_no_control_probes(self):
        lab['verify_services']([], 'control')
        with self.assertRaises(ValueError):
            lab['verify_services']([b'RNG_OK'], 'control')

    def test_medium(self):
        payload = bytes(range(251)) * 5
        disk = media(payload)
        self.assertEqual(len(disk), 8 * 1024 * 1024)
        self.assertEqual(disk[510:512], b'\x55\xaa')
        self.assertEqual(disk[512:65*512], disk[65*512:129*512])
        self.assertEqual(struct.unpack_from('<3H', disk, 512+8), (5, 6, 0xffff))
        self.assertEqual(disk[129*512:129*512+11], b'EFI        ')
        self.assertEqual(disk[161*512+64:161*512+75], b'BOOT       ')
        self.assertEqual(disk[162*512+64:162*512+75], b'BOOTAA64EFI')
        self.assertEqual(struct.unpack_from('<HI', disk, 162*512+64+26), (4, len(payload)))
        self.assertEqual(disk[163*512:163*512+len(payload)], payload)

    def test_size_limits(self):
        for buf in (b'', bytes(1024*1024+1)):
            with self.assertRaises(ValueError):
                media(buf)

    def test_control_retries(self):
        events = [b'START', b'REFUSED']
        verify(events, 'control')
        verify(events * 2, 'control')
        for seq in ([], events + [b'START'], events + [b'VERIFIED'], [b'START', b'FAIL']):
            with self.assertRaises(ValueError):
                verify(seq, 'control')

    def test_partial(self):
        seq = [b'START', b'VERIFIED', b'VERIFIED', b'INTERRUPTED', b'RESTORED']
        verify(seq, 'partial')
        for bad in (seq[:-1], seq[:-1]+[b'FAIL'], seq[:2]+seq[3:]):
            with self.assertRaises(ValueError):
                verify(bad, 'partial')
        with self.assertRaises(ValueError):
            verify(seq, 'marked')

    def test_complete(self):
        seq = [b'START', b'TRANSLATED'] + [b'VERIFIED'] * 3 + [b'RESTORED']
        verify(seq, 'marked')
        for bad in (seq[:-1], seq + seq, seq[1:], seq + [b'FAIL']):
            with self.assertRaises(ValueError):
                verify(bad, 'marked')


if __name__ == '__main__':
    unittest.main()
