"""Run only the reviewed m1n1 Windows host tests from the release gitlink."""
from pathlib import Path
import subprocess as sp
import tempfile
import unittest

PIN = '57541fa9930776f68beefdf5470b7ac2a25faf73'


class UpstreamIRQ(unittest.TestCase):
    def run_case(self, name):
        with tempfile.TemporaryDirectory(dir='build') as tmp:
            root = Path(tmp)
            (root/'src').mkdir()
            (root/'tests').mkdir()
            case = f'tests/{name}_test.c'
            for path in ('LICENSE', case, f'src/{name}.c', f'src/{name}.h'):
                data = sp.check_output(['git', '--no-replace-objects', '-C',
                                        'upstream/paulsmir/m1n1_windows', 'show', f'{PIN}:{path}'])
                (root/path).write_bytes(data)
            sp.run(['clang', '-std=c11', '-Wall', '-Wextra', '-Werror', '-UNDEBUG',
                    f'-D{name.upper()}_HOST_TEST', case, f'src/{name}.c', '-o', 'check'],
                   cwd=root, check=True)
            result = sp.check_output(['./check'], cwd=root, timeout=5, text=True)
            self.assertEqual(result, f'{name}_test: ok\n')

    def test_sgi_pending(self):
        self.run_case('hv_sgi_pending')

    def test_vgic_redist(self):
        self.run_case('hv_vgic_redist')


if __name__ == '__main__':
    unittest.main()
