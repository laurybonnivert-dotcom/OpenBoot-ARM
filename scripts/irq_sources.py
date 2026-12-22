"""Extract only reviewed interrupt helpers from local m1n1 Git objects."""
from pathlib import Path
import subprocess as sp

RELEASE = '57541fa9930776f68beefdf5470b7ac2a25faf73'
ROBUST = '896c1cba5723694f5f20952a03e8a2bed79a55ca'
REVIEWED = {
    RELEASE: {'hv_sgi_pending', 'hv_vgic_redist', 'hv_vgic_diag'},
    ROBUST: {'hv_sgi_target', 'hv_vgic_diag'},
}


def extract(root: Path, name='hv_sgi_target', pin=ROBUST, *, with_test=False):
    if name not in REVIEWED[pin]:
        raise ValueError(f'Unreviewed source {name} at {pin}')
    dest = root/'m1n1-irq'
    (dest/'src').mkdir(parents=True)
    paths = ['LICENSE', f'src/{name}.c', f'src/{name}.h']
    if with_test:
        (dest/'tests').mkdir()
        paths.append(f'tests/{name}_test.c')
    for path in paths:
        data = sp.check_output(['git', '--no-replace-objects', '-C',
                                'upstream/paulsmir/m1n1_windows', 'show', f'{pin}:{path}'])
        (dest/path).write_bytes(data)
    return dest
