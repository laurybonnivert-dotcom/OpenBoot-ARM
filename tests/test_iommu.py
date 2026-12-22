"""Offline checks for registry associations and pinned m1n1 driver boundaries."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, 'scripts')
from iommu_probe import bridges, cell, parent, resolve

PIN = '57541fa9930776f68beefdf5470b7ac2a25faf73'


def source(name):
    return subprocess.check_output(['git', '-C', 'upstream/paulsmir/m1n1_windows', 'show',
                                    PIN + ':src/' + name + '.c'], text=True)


class Devices(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path('tests/j614s-iommu.json').read_text())
        self.rows = [('', 'apcie0'), ('  ', 'pci-bridge0'), ('  | ', 'wlan'),
                     ('  | ', 'bluetooth-pcie'), ('  ', 'pci-bridge1'), ('    ', 'pcie-sdreader')]
        self.refs = {'wlan': 19, 'bluetooth-pcie': 3, 'pcie-sdreader': 8}
        self.mappers = {'mapper-apcie0-wlan': ('dart-apcie0', 19, 1),
                        'mapper-apcie0-bt': ('dart-apcie0', 3, 2),
                        'mapper-apcie1': ('dart-apcie1', 8, 1)}

    def test_connections(self):
        ports = bridges(self.rows * 2)
        pcie = json.loads(Path('tests/j614s-apcie0.json').read_text())
        self.assertEqual(sorted(set(ports.values())), pcie['bridges'])
        self.assertEqual(self.data['controllers']['apcie0'], pcie['compatible'])
        actual = resolve(ports, self.mappers, self.refs)
        self.assertEqual(actual, self.data['devices'])

    def test_missing_and_conflicting_references(self):
        with self.assertRaises(ValueError):
            resolve(bridges(self.rows), self.mappers, dict(self.refs, wlan=42))
        self.mappers['mapper-apcie1'] = ('dart-apcie1', 19, 1)
        with self.assertRaises(ValueError):
            resolve(bridges(self.rows), self.mappers, self.refs)
        for rows in (self.rows[:-1], self.rows + [('    ', 'wlan')]):
            with self.assertRaises(ValueError):
                bridges(rows)

    def test_duplicate_nodes(self):
        pci = '+-o wlan@0\n"name" = <"wlan">\n"device_type" = <"pcie-device">\n"iommu-parent" = <13000000>\n'
        other = '+-o wlan\n"device_type" = <"wlan">\n'
        self.assertEqual(parent(pci + other + pci, 'wlan'), 19)
        for text in (other, pci + pci.replace('1300', '1200'), pci.replace('1300', '00')):
            with self.assertRaises(ValueError):
                parent(text, 'wlan')
        with self.assertRaises(ValueError):
            cell(pci + pci, 'iommu-parent')

    def test_dart_profile(self):
        dart = source('dart')
        for n in ('dart-apcie0', 'dart-apcie1'):
            compat = self.data['controllers'][n]
            self.assertEqual(compat, 'dart,t8110')
            self.assertIn('adt_is_compatible(adt, node, "' + compat + '")', dart)
        self.assertRegex(source('hv_apcie_dma'), r'#define DART_ERROR_REG\s+0x40\s+/\* dart.c DART_T8020_ERROR')

    def test_ans_profile(self):
        self.assertEqual(self.data['ans_parent'], dict(name='sart-ans',
                         compatible='sart,coastguard', version=3))
        self.assertIn('sart->get_entry = sart3_get_entry', source('sart'))
        self.assertIn('chip_id!=T8103', source('hv_ans_platform'))

    def test_aic_profile(self):
        self.assertEqual(self.data['interrupt_parent'], 'aic,3')
        self.assertIn('adt_is_compatible(adt, node, "aic,3")', source('aic'))


if __name__ == '__main__':
    unittest.main()
