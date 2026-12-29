"""Surveillance du banc WinPE, testable sans Unicorn ni média Windows."""
import argparse
import hashlib
from pathlib import Path
import signal
import struct
import threading

STRIDE = 2560 * 4
FRAME_BYTES = STRIDE * 1600
LEFT = 60 * 4
LINE_BYTES = 960 * 4
PREFIX = 160 * 4
BG = bytes.fromhex('0c0c0c00')
START = 102
BOTTOM = 563  # Première rangée de la bordure, après les 30 cellules de 16 px.
# Rendu de X:\Windows\System32> puis de la même ligne avec wpeinit.
PROMPT = '2bad73983c7806d4c1059e790e3ac0cfff1570602ec18db384426e743f4fd463'
STARTUP = '5f52ec30d41cb4e27c4ef08ade76f901a24608ed3d957108e70b465b42b0432e'
SHELLS = frozenset(('cmd.exe', 'conhost.exe', 'winpeshl.exe', 'wpeinit.exe'))


def inspect_frame(frame, *, scrolled=False):
    """Retenir uniquement la dernière invite de la console du WIM épinglé."""
    if len(frame) != FRAME_BYTES:
        raise ValueError('surface vidéo incomplète')

    def row(y):
        pos = y*STRIDE + LEFT
        return frame[pos:pos+LINE_BYTES]

    def glyphs(y, width):
        return b''.join(row(i)[:width] for i in range(y, y+13))

    blank = BG * (LINE_BYTES // 4)
    if scrolled:
        # Fenêtre 120 x 30 du profil. La commande initiale a pu disparaître.
        # Exiger une ligne de commande suivie de sa sortie, puis le dernier
        # chevron en bas de fenêtre. Ne jamais utiliser pour valider wpeinit.
        grid = range(START-16, BOTTOM-12, 16)
        prompts = [y for y in grid if hashlib.sha256(glyphs(y, PREFIX)).hexdigest() == PROMPT]
        if len(prompts) < 2 or prompts[-1] != grid[-1]:
            return 'dernière invite en bas de fenêtre absente', None
        prev, last = prompts[-2:]
        if (not any(row(i)[PREFIX:] != blank[PREFIX:] for i in range(prev, prev+11))
                or not any(row(i) != blank for i in range(prev+16, last-2))):
            return 'commande ou sortie précédente absente', None
        first = glyphs(last, PREFIX)
        candidates = (last,)
    else:
        first = glyphs(START, PREFIX)
        if (hashlib.sha256(first).hexdigest() != PROMPT or
                hashlib.sha256(glyphs(START, 216*4)).hexdigest() != STARTUP):
            return 'rendu de démarrage inconnu', None
        candidates = range(BOTTOM-13, START+15, -1)

    # Partir du bas. Une ancienne invite suivie de texte ne compte jamais.
    for y in candidates:
        if row(y)[:PREFIX] != first[:PREFIX] or glyphs(y, PREFIX) != first:
            continue
        # Curseur clignotant du profil 8 × 16. Accepter le rectangle
        # complet observé ou le fond, jamais un fragment de caractère.
        end = PREFIX + 8*4
        cursor = bytes.fromhex('cccccc00') * 8
        visible = row(y+9)[PREFIX:end] == cursor
        for offset in range(min(16, BOTTOM-y)):
            cell = cursor if visible and 9 <= offset <= 12 else blank[PREFIX:end]
            if row(y+offset)[PREFIX:] != cell + blank[end:]:
                return 'texte après le chevron', None
        if any(row(i) != blank for i in range(y+16, BOTTOM)):
            return 'sortie sous une ancienne invite', None
        return 'invite vide visible', y
    return 'wpeinit visible sans retour confirmé', None


def prompt_line(frame):
    return inspect_frame(frame)[1]


def inspect_bmp(stream, *, scrolled=False):
    """Lire le format exact produit par save_frame, sans décodeur graphique."""
    header = struct.pack('<2sIHHIIiiHH6I', b'BM', 54+FRAME_BYTES, 0, 0, 54, 40,
                         2560, -1600, 1, 32, 0, FRAME_BYTES, 0, 0, 0, 0)
    if stream.read(54) != header:
        raise ValueError('en-tête BMP différent du profil GOP')
    data = stream.read(FRAME_BYTES+1)
    if len(data) != FRAME_BYTES:
        raise ValueError('longueur BMP incorrecte')
    return inspect_frame(data, scrolled=scrolled)


class PromptWatch:
    """Deux observations espacées, à la même position et sur le même démarrage."""
    def __init__(self):
        self.programs = set()
        self.candidate = None
        self.next_check = 0

    def process(self, name):
        key = name.lower() if name else ''
        if key not in SHELLS:
            return False
        # Une nouvelle console ou un nouveau wpeinit invalide le premier relevé.
        self.programs.add(key)
        self.candidate = None
        return True

    def inspect(self, now, read):
        if self.programs != SHELLS or now < self.next_check:
            return None
        self.next_check = now + 3
        previous = self.candidate
        self.candidate = prompt_line(read())
        if self.candidate == previous:
            return self.candidate
        return None


class LabStop:
    """Interruption coopérative, limitée au moteur attaché à cet essai."""
    def __init__(self, marker):
        self.marker = marker
        self.requested = False
        self.vm = None
        self.done = threading.Event()
        self.worker = threading.Thread(target=self._watch, daemon=True)

    def _request(self, signum, frame):
        # Ne pas lever KeyboardInterrupt depuis un rappel ctypes.
        self.requested = True

    def _watch(self):
        while not self.done.wait(0.2):
            if self.requested or self.marker.is_file():
                self.requested = True
                if self.vm is not None:
                    # Comme le délai de run_bounded. Réessayer si l’arrêt
                    # tombe entre deux appels successifs à emu_start.
                    self.vm.emu_stop()

    def __enter__(self):
        self.previous = signal.signal(signal.SIGINT, self._request)
        try:
            self.worker.start()
        except BaseException:
            signal.signal(signal.SIGINT, self.previous)
            raise
        return self

    def __exit__(self, kind, value, traceback):
        self.done.set()
        self.worker.join()
        signal.signal(signal.SIGINT, self.previous)
        self.vm = None
        if self.requested:
            print('Essai WinPE interrompu, résultat non validé', flush=True)
            raise SystemExit(130) from None


def main():
    parser = argparse.ArgumentParser(description='Relire une capture GOP du banc WinPE')
    parser.add_argument('--scrolled', action='store_true',
                        help='relire une fin de session après défilement, sans valider wpeinit')
    parser.add_argument('capture', type=Path)
    args = parser.parse_args()
    try:
        with args.capture.open('rb') as stream:
            state, y = inspect_bmp(stream, scrolled=args.scrolled)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(state)
    if y is None:
        return 1
    print(f'Position verticale {y} px. Image isolée, stabilité et saisie non vérifiées.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
