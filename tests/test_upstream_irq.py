"""Run only the reviewed m1n1 Windows host tests from pinned revisions."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

sys.path.insert(0, 'scripts')
from irq_sources import extract, RELEASE, ROBUST


class UpstreamIRQ(unittest.TestCase):
    def run_case(self, name, pin=RELEASE):
        with tempfile.TemporaryDirectory(dir='build') as tmp:
            root = extract(Path(tmp), name, pin, with_test=True)
            case = f'tests/{name}_test.c'
            sp.run(['clang', '-std=c11', '-Wall', '-Wextra', '-Werror', '-UNDEBUG',
                    f'-D{name.upper()}_HOST_TEST', case, f'src/{name}.c', '-o', 'check'],
                   cwd=root, check=True)
            result = sp.check_output(['./check'], cwd=root, timeout=5, text=True)
            self.assertEqual(result, f'{name}_test: ok\n')

    def test_sgi_target(self):
        self.run_case('hv_sgi_target', ROBUST)

    def test_diag_release(self):
        self.run_case('hv_vgic_diag')

    def test_diag_robust(self):
        self.run_case('hv_vgic_diag', ROBUST)

    def test_sgi_pending(self):
        self.run_case('hv_sgi_pending')

    def test_vgic_redist(self):
        self.run_case('hv_vgic_redist')


if __name__ == '__main__':
    unittest.main()
