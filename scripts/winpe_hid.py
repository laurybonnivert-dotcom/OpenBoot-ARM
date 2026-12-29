"""Test boîte noire WinPE ARM64 sur QEMU virt, sans agent dans l'invité."""
import argparse
import bz2
from hashlib import sha256
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time

from mu_media import BCD, BOOT, SDI, WIM, winpe, fat32, esp
from mu_volume import require

LAB = Path('cache/qemu-lab/hid')
BIOS = LAB/'qemu-11.2.0/pc-bios'
PINS = {
    BCD: '18582af647e3d089ff560500fa90ac8bf3cd55ba56011ed9707647f73bfa6e6c',
    SDI: 'cd2c00ce027687ce4a8bdc967f26a8ab82f651c9becd703658ba282ec49702bd',
    BOOT: 'fae47d78487e781aa06466775cb461adeb7ff7f887fe2c15295bb2eb4f4954e1',
    WIM: '673bfc827157c76000abedc7ccdc39489cc85d66fe0931a871efe52279bb346e',
}


def prepare(media, tmp):
    files = winpe(media)
    for name, digest in PINS.items():
        require(sha256(files[name]).hexdigest() == digest, name)
    volume = fat32(files)
    files.clear()
    (tmp/'pe.img').write_bytes(esp(volume))
    for kind, digest in (
        ('code', '67b319d14dc0d20333950b22df5732c8f1a5d39de22208783341be2f9052d3c0'),
        ('vars', 'b3b855c5a80310168051164986855692d1bdb06e67619856177965cd87c6774f'),
    ):
        data = bz2.decompress((BIOS/f'edk2-aarch64-{kind}.fd.bz2').read_bytes())
        require(sha256(data).hexdigest() == digest, kind)
        (tmp/f'{kind}.fd').write_bytes(data)


def command(tmp):
    return [LAB/'out/qemu-system-aarch64', '-L', BIOS, '-machine', 'virt,gic-version=3,acpi=on',
            '-accel', 'tcg', '-cpu', 'max', '-smp', '1', '-m', '2048M',
            '-nodefaults', '-no-user-config', '-display', 'none', '-monitor', 'none',
            '-nic', 'none', '-no-reboot', '-serial', 'file:'+str(tmp/'serial.log'), '-qmp', 'stdio',
            '-drive', f'if=pflash,unit=0,format=raw,readonly=on,file={tmp}/code.fd',
            '-drive', f'if=pflash,unit=1,format=raw,file={tmp}/vars.fd',
            '-drive', f'if=none,id=lab,format=raw,readonly=on,file={tmp}/pe.img',
            '-device', 'virtio-blk-device,drive=lab,bootindex=1',
            '-device', 'ramfb', '-device', 'qemu-xhci,id=xhci',
            '-device', 'usb-kbd,id=keys,bus=xhci.0', '-object', 'rng-builtin,id=entropy',
            '-device', 'virtio-rng-device,rng=entropy']


class QMP:
    def __init__(self, proc, deadline):
        self.proc = proc
        self.deadline = deadline
        self.buffer = b''
        require('QMP' in self.read(), 'accueil QMP')
        self.call('qmp_capabilities')

    def read(self):
        while b'\n' not in self.buffer:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0 or not select.select([self.proc.stdout], [], [], min(10, remaining))[0]:
                raise TimeoutError('réponse QMP')
            data = os.read(self.proc.stdout.fileno(), 65536)
            require(data, 'QEMU arrêté')
            self.buffer += data
        line, self.buffer = self.buffer.split(b'\n', 1)
        return json.loads(line)

    def call(self, cmd, **args):
        if time.monotonic() >= self.deadline:
            raise TimeoutError('durée du banc')
        msg = json.dumps({'execute': cmd, 'arguments': args}).encode() + b'\n'
        self.proc.stdin.write(msg)
        self.proc.stdin.flush()
        while True:
            result = self.read()
            if 'event' not in result:
                require('return' in result, str(result))
                return result['return']


def type_keys(qmp, keys):
    for key in keys:
        for down in (True, False):
            event = {'type': 'key', 'data': {'down': down, 'key': {'type': 'qcode', 'data': key}}}
            qmp.call('input-send-event', events=[event])
            time.sleep(.08)


def run(media, interactive):
    root = Path.cwd()
    require(root == Path('/Volumes/VM:IA/OpenBoot-ARM'), 'dépôt du SSD requis')
    for folder in (media, LAB, Path('build')):
        require(folder.resolve().is_relative_to(root) and folder.stat().st_dev == root.stat().st_dev,
                'fichiers du banc hors SSD')
    out = Path(tempfile.mkdtemp(dir='build', prefix='winpe-hid.')).resolve().relative_to(Path.cwd())
    print(out, flush=True)
    with tempfile.TemporaryDirectory(dir=out) as folder, (out/'qemu.log').open('xb') as err:
        tmp = Path(folder).resolve().relative_to(Path.cwd())
        prepare(media, tmp)
        with subprocess.Popen(command(tmp), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=err) as proc:
            try:
                session(QMP(proc, time.monotonic()+480), out/'screen.ppm', interactive)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()


PROMPT = '4393e7394687756373963b51fcf2732bd7921010501b62c76c6c53acf359da54'
START = '4a82848e2dc60ed4532532654d5529633b86f8737cc9529e779536be6e130eec'
TYPO = '525d81da441ed1f89d1b2df034cb2cecb456d5fcb578bbd43112780ecf63ef60'
# Commande, réponse et nombre de lignes intermédiaires vides de cmd.exe.
EXPECTED = {
    'ver': ('8548270d1b28263d87e3feb8b8aa66e4cf8cfc092ba0dc69d6482fd81006aba3',
            'Microsoft Windows [Version 10.0.26100.1]',
            '08bdbc34cb9ac2edecf3e3fcdfc4386e28e48a946bdbfa7e4103f92bc084d178', 1),
    'cd': ('8db1894710a25b4ec34efe2a4730640e4c104cbb75185e1d7bc5dcfa6f736ee7',
           r'X:\Windows\System32',
           '3f60317bcfe94d8a1d085dec1720db5f5f3957d5eb5e698585be83d478aef31c', 0),
    'echo test 6040': ('2caf44cb2145190ab61454bce3ed79b453466b6d93cad7c3e06f81688b429b76',
                       'test 6040',
                       'a8c28064a3dfbbb01377ee7c876cc92a46ee0c4a2f77db36e7f345aa41756f89', 0),
}

HEADER = b'P6\n800 600\n255\n'
LEFT, RIGHT = 8, 775
TOP, BOTTOM = 102, 563
BG = b'\x0c' * 3


def matches(frame, lines):
    """Profil ramfb 800×600. Vérifier tout l'historique et la zone sous la saisie."""
    if len(frame) != len(HEADER)+800*600*3 or not frame.startswith(HEADER):
        return False
    if not lines or not lines[-1] or TOP+16*len(lines) > BOTTOM:
        return False

    def row(y):
        pos = len(HEADER) + 3*(800*y+LEFT)
        return frame[pos:pos+3*(RIGHT-LEFT)]

    blank = BG*(RIGHT-LEFT)
    for n, line in enumerate(lines):
        y = TOP + 16*n
        if line is None:
            if any(row(i) != blank for i in range(y, y+16)):
                return False
            continue
        count, digest = line
        end = count*8*3
        glyphs = b''.join(row(i)[:end] for i in range(y, y+13))
        if sha256(glyphs).hexdigest() != digest:
            return False
        # Le curseur clignote uniquement à la fin de la dernière ligne.
        visible = n == len(lines)-1 and row(y+9)[end:end+24] == b'\xcc'*24
        for offset in range(16):
            expected = blank[end:]
            if visible and 9 <= offset <= 12:
                expected = b'\xcc'*24 + expected[24:]
            if row(y+offset)[end:] != expected:
                return False
    return all(row(i) == blank for i in range(y+16, BOTTOM))


def wait_screen(qmp, path, lines, label, timeout=30):
    end = min(qmp.deadline, time.monotonic() + timeout)
    while time.monotonic() < end:
        qmp.call('screendump', filename=str(path))
        if matches(path.read_bytes(), lines):
            print(label, flush=True)
            return
        time.sleep(2 if timeout > 30 else .4)
    raise TimeoutError('écran attendu absent — ' + label)


def read_command(deadline):
    """Lire au plus une ligne, y compris si un tube s'arrête au milieu."""
    end = min(deadline, time.monotonic()+90)
    line = bytearray()
    while len(line) <= 32:
        remaining = end-time.monotonic()
        if remaining <= 0 or not select.select([0], [], [], remaining)[0]:
            raise TimeoutError('saisie')
        char = os.read(0, 1)
        if not char:
            require(not line, 'saisie incomplète')
            return None
        if char == b'\n':
            cmd = line.removesuffix(b'\r').decode('ascii')
            if cmd == ':quit':
                return None
            require(cmd in EXPECTED, 'commande hors scénario')
            return cmd
        line.extend(char)
    raise ValueError('saisie trop longue')


def session(qmp, path, interactive=False):
    for name, kind in [('xhci', 'qemu-xhci'), ('keys', 'usb-kbd')]:
        require(qmp.call('qom-get', path='/machine/peripheral/'+name, property='type') == kind, kind)
    lines = [(27, START), None]
    prompt = (20, PROMPT)
    wait_screen(qmp, path, lines+[prompt], 'Invite après wpeinit', 300)
    for index in range(6 if interactive else len(EXPECTED)):
        if interactive:
            print('WinPE [ver, cd, echo test 6040, :quit] > ', end='', flush=True)
            cmd = read_command(qmp.deadline)
            if cmd is None:
                break
            wait_screen(qmp, path, lines+[prompt], 'Invite disponible')
        else:
            cmd = tuple(EXPECTED)[index]
        typed, answer, rendered, gap = EXPECTED[cmd]
        if cmd == 'ver' and not interactive:
            type_keys(qmp, 'vev')
            wait_screen(qmp, path, lines+[(23, TYPO)], 'vev visible avant correction')
            type_keys(qmp, ['backspace', 'r'])
        else:
            type_keys(qmp, ['spc' if c == ' ' else c for c in cmd])
        lines.append((20+len(cmd), typed))
        wait_screen(qmp, path, lines, 'Saisie vérifiée — '+cmd)
        type_keys(qmp, ['ret'])
        lines.extend([None]*gap + [(len(answer), rendered), None])
        wait_screen(qmp, path, lines+[prompt], 'Réponse et invite vérifiées — '+answer)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('media', type=Path)
    parser.add_argument('--interactive', action='store_true')
    args = parser.parse_args()
    run(args.media, args.interactive)
