import runpy,sys,unittest
from pathlib import Path
folder=Path(sys.argv.pop(1))
verify=runpy.run_path('scripts/check-acpi.py')['verify']
class Tables(unittest.TestCase):
    def setUp(self):
        self.raw=[bytearray((folder/(s+'.raw')).read_bytes()) for s in ('madt','pptt','gtdt')]
    def test_reference(self):
        self.assertEqual(verify(*self.raw)['gicr'],'0xf10000000')
    def test_truncation(self):
        self.raw[0][716]=0
        with self.assertRaisesRegex(ValueError,'GICR'): verify(*self.raw)
    def test_uid(self):
        self.raw[1][88]=5
        with self.assertRaisesRegex(ValueError,'UID'): verify(*self.raw)
    def test_timer(self):
        self.raw[2][64]=17
        with self.assertRaisesRegex(ValueError,'timer'): verify(*self.raw)
    def test_zero_entry(self):
        self.raw[0][45]=0
        with self.assertRaisesRegex(ValueError,'entry length'): verify(*self.raw)
    def test_short(self):
        self.raw[0].pop()
        with self.assertRaisesRegex(ValueError,'header'): verify(*self.raw)
unittest.main()
