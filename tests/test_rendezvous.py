"""Tester les deux voies de rendez-vous compilées à partir de la révision épinglée."""
import hashlib
from pathlib import Path
import re
import subprocess as sp
import tempfile
import unittest

PIN = '57541fa9930776f68beefdf5470b7ac2a25faf73'
UP = Path('upstream/paulsmir/m1n1_windows')
HASHES = {
    'src/hv.c': 'df1cabf749350f27534c8716909a884cea5540edc95fc0e45909ab91905f2681',
    'src/hv_exc.c': 'fb9b0d0154d5b7bdd70a513029bb15ec03680af2c2d7886773ffba7c25cf4365',
    'src/hv_fiq_fast_path.c': '94098288293fe4310e39a84caf57e4463319583fe4496e0558d3bfea0aae488c',
    'src/hv_fiq_fast_path.h': 'b5417f6fef8c331684ecb762b9e9fae6293969618c328d8ff808d7efde2ff806',
    'tests/hv_fiq_fast_path_test.c': '4a9fdffb239ecad21fc622ac72173fa4bcdf1d2492f2cafdb4d9c746f12ce906',
}
CASES = ('bounds', 'pending_stop', 'busy', 'empty', 'all', 'timeout_retry', 'other_stuck',
         'retry_stop', 'lost_stop', 'park', 'quarantine', 'required', 'required_timeout', 'late_fiq')


def prepare(root):
    for path, digest in HASHES.items():
        if (UP/'.git').exists():
            data = sp.check_output(['git', '--no-replace-objects', '-C', UP, 'show', PIN+':'+path])
        else:
            data = (UP/path).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f'Source non conforme à {PIN} pour {path}')
        (root/path).parent.mkdir(exist_ok=True)
        (root/path).write_bytes(data)
    sp.run(['git', 'apply', '--directory='+str(root), 'port/rendezvous.patch'], check=True)
    hv = (root/'src/hv.c').read_text()
    (root/'wait.inc').write_text(hv[hv.index('static u64 ob_wait_guest'):hv.index('void hv_pin_cpu(')])
    exc = (root/'src/hv_exc.c').read_text()
    conditions = re.findall(r'if \((hv_fiq_secondary_fast_complete\(true,.*?)\) \{', exc, re.S)
    if len(conditions) != 1:
        raise ValueError('Condition de retour FIQ ambiguë')
    condition = conditions[0].replace('!!(mrs(ISR_EL1) & 0x40)', 'physical')
    (root/'fast.inc').write_text(condition.replace('!!(mrs(HCR_EL2) & HCR_VI)', 'virtual_irq'))
    flags = ['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-UNDEBUG',
             '-DHV_FIQ_FAST_PATH_HOST_TEST', '-I', root/'src', '-I', root,
             root/'src/hv_fiq_fast_path.c']
    for src, name in [(root/'tests/hv_fiq_fast_path_test.c', 'fiq'), ('tests/rendezvous_host.c', 'rv')]:
        sp.run([*flags, src, '-o', root/name], check=True)


class Rendezvous(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(dir='build')
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve().relative_to(Path.cwd().resolve())
        prepare(cls.root)

    def test_upstream_fiq(self):
        self.assertEqual(sp.check_output([self.root/'fiq'], timeout=5), b'hv_fiq_fast_path_test: ok\n')


def check_case(case):
    def run(self):
        sp.run([self.root/'rv', case], check=True, timeout=5)
    return run


for name in CASES:
    setattr(Rendezvous, 'test_'+name, check_case(name))

if __name__ == '__main__':
    unittest.main()
