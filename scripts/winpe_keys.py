"""Créer une copie de travail du WIM du banc avec la sonde clavier de console."""
import hashlib
from pathlib import Path
import subprocess
import tempfile

from mu_volume import require

SYSTEM = 'Windows/System32/'
START = SYSTEM+'startnet.cmd'
PROGRAM = SYSTEM+'OBKEYS.EXE'
ORIGINAL = b'wpeinit\r\n'
# /b conserve la console de cmd.exe. Le programme ne reçoit aucun argument.
SCRIPT = ORIGINAL + b'@set "OB_WPEINIT_RC=%errorlevel%"\r\n' + b'@start "" /b X:\\Windows\\System32\\OBKEYS.EXE\r\n'
LINK = Path('cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin/rust-lld')
EXPORTS = ('GetStdHandle', 'GetEnvironmentVariableA', 'GetConsoleMode', 'GetConsoleScreenBufferInfo',
           'SetConsoleScreenBufferSize', 'ReadConsoleOutputCharacterW', 'WriteConsoleInputW', 'Sleep', 'ExitProcess')


def compile_probe(folder, interactive=False):
    source = Path('port/winpe_keys.c').resolve()
    linker = str(LINK.resolve())
    (folder/'apis.def').write_text('LIBRARY KERNEL32.dll\nEXPORTS\n' + '\n'.join(EXPORTS) + '\n')
    subprocess.run([linker, '-flavor', 'link', '/lib', '/machine:arm64', '/def:apis.def',
                    '/out:apis.lib'], cwd=folder, check=True, timeout=30)
    subprocess.run(['clang', '--target=aarch64-pc-windows-msvc', '-ffreestanding', '-fshort-wchar',
                    *(['-DOB_INTERACTIVE'] if interactive else []),
                    '-O2', '-Wall', '-Wextra', '-Werror', '-mgeneral-regs-only',
                    '-fno-stack-protector', '-c', source, '-o', 'winpe_keys.obj'],
                   cwd=folder, check=True, timeout=30)
    subprocess.run([linker, '-flavor', 'link', '/machine:arm64', '/subsystem:console',
                    '/entry:entry', '/nodefaultlib', '/timestamp:0', '/out:OBKEYS.EXE',
                    'winpe_keys.obj', 'apis.lib'], cwd=folder, check=True, timeout=30)
    return (folder/'OBKEYS.EXE').read_bytes()


def with_keys(original, expected, *, interactive=False):
    require(hashlib.sha256(original).hexdigest() == expected, 'WIM de départ inconnu')
    with tempfile.TemporaryDirectory(dir='build', prefix='winpe-keys.') as tmp:
        folder = Path(tmp)
        image = folder/'copy.wim'
        image.write_bytes(original)

        def extract(name):
            return subprocess.check_output(['wimlib-imagex', 'extract', 'copy.wim', '1',
                                            name, '--to-stdout'], cwd=folder, timeout=30)

        require(extract(START) == ORIGINAL, 'startnet.cmd différent du profil')
        probe = compile_probe(folder, interactive)
        (folder/'startnet.cmd').write_bytes(SCRIPT)
        update = f'add OBKEYS.EXE /{PROGRAM}\nadd startnet.cmd /{START}\n'
        subprocess.run(['wimlib-imagex', 'update', 'copy.wim', '1', '--threads=1'],
                       cwd=folder, input=update.encode('ascii'), check=True, timeout=90)
        require(extract(START) == SCRIPT and extract(PROGRAM) == probe, 'copie de test incomplète')
        require(image.stat().st_size <= len(original)+(8 << 20), 'taille du WIM de test')
        print('Copie WIM temporaire, sonde ARM64', hashlib.sha256(probe).hexdigest(), flush=True)
        return image.read_bytes()
