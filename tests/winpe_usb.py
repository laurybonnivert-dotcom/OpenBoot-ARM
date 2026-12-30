"""Profil WinPE avec la DSDT native et XHC1 sur le SPI 857."""
from dataclasses import replace
import hashlib
import os
import select

from mu_boot import END, RAM, require
from mu_stage2 import BACKING, LOW, LOW_END
from mu_xhci import BASE
from mu_keyboard import Keyboard, PORT
import test_hv_irq as irq


def check_xhc1(dsdt):
    require(hashlib.sha256(dsdt).hexdigest() ==
            'e248059bcdc869d2a28ac2a980e2d7ccc95ccb3b835122b716d645baa631c1d6',
            'DSDT native attendue')
    print('DSDT native, XHC1 actif', hex(BASE), 'SPI 857', flush=True)


def usage(c):
    if 'a' <= c <= 'z':
        return ord(c)-ord('a')+4
    if '1' <= c <= '9':
        return ord(c)-ord('1')+30
    return {'0': 39, ' ': 44, '/': 56, '.': 55, '\b': 42, '\n': 40}[c]


def surface(vm):
    # Même rendu de glyphes que QEMU. Ne prélever que la zone de texte.
    import winpe_hid as screen
    from mu_boot import FB
    from winpe_console import STRIDE, LEFT
    width = screen.RIGHT-screen.LEFT
    result = bytearray(screen.HEADER)+bytearray(800*600*3)
    raw = vm.mem_read(FB+screen.TOP*STRIDE, (screen.BOTTOM-screen.TOP)*STRIDE)
    for y in range(screen.TOP, screen.BOTTOM):
        i = (y-screen.TOP)*STRIDE + LEFT
        row = raw[i:i+width*4]
        j = len(screen.HEADER)+3*(800*y+screen.LEFT)
        for channel in range(3):
            result[j+channel:j+3*width:3] = row[2-channel::4]
    return result


class Input:
    # Six sorties de ver, y compris les blancs, tiennent sans défilement.
    limit = 6

    def __init__(self, fd=0):
        self.fd = fd
        self.pending = bytearray()
        self.waiting = False

    def poll(self, done, choices):
        if done == self.limit:
            return None
        if not self.waiting:
            print(f'USB [{done+1}/{self.limit}]', *choices, ':corriger :quit >', flush=True)
            self.waiting = True
        for _ in range(64):
            if not select.select([self.fd], [], [], 0)[0]:
                return ''
            c = os.read(self.fd, 1)
            if not c:
                require(not self.pending, 'ligne USB incomplète')
                return None
            if c == b'\n':
                self.waiting = False
                cmd = self.pending.removesuffix(b'\r').decode('ascii', 'replace')
                self.pending.clear()
                if cmd == ':quit':
                    return None
                if cmd == ':corriger' or cmd in choices:
                    return cmd
                print('Ligne refusée, aucune frappe transmise', flush=True)
                return ''
            if len(self.pending) < 64:
                self.pending.extend(c)
        return ''


def repeated_keys(frame, lines):
    # Les quatre commandes du menu n’ont aucune lettre doublée. Accepter
    # pour effacement seulement les répétitions de cellules de 8 × 13 px.
    import winpe_hid as screen
    count, expected = lines[-1]
    y = screen.TOP+16*(len(lines)-1)
    if not frame.startswith(screen.HEADER) or y+16 > screen.BOTTOM:
        return 0
    start = len(screen.HEADER)+3*(800*y+screen.LEFT)
    rows = [frame[start+2400*i:start+2400*i+24*(count+4)] for i in range(13)]
    if not all(len(row) == 24*(count+4) for row in rows):
        return 0
    keep = list(range(20))
    previous = None
    for i in range(20, count+4):
        cell = tuple(row[24*i:24*(i+1)] for row in rows)
        if cell != previous:
            keep.append(i)
        previous = cell
        if len(keep) > count:
            break
        if len(keep) != count or i+1 <= count:
            continue
        compact = b''.join(row[24*j:24*(j+1)] for row in rows for j in keep)
        if hashlib.sha256(compact).hexdigest() != expected:
            continue
        # Vérifier aussi l’historique, le curseur et le reste de l’écran.
        raw = b''.join(row[:24*(i+1)] for row in rows)
        if screen.matches(frame, lines[:-1]+[(i+1, hashlib.sha256(raw).hexdigest())]):
            return i+1-20
    return 0


class Commands:
    def __init__(self, reader=None):
        import winpe_hid as screen
        self.screen = screen
        self.lines = [(27, screen.START), None]
        self.reader = reader
        self.choices = dict(screen.EXPECTED)
        self.commands = iter(screen.EXPECTED)
        if reader is not None:
            self.choices['dir /b cmd.exe'] = (
                '318444b04fb2fcc9e46f32d1c9eb1619de3972ca81a4d1f7ff541c972104f577',
                'cmd.exe', 'df9d635613824f48c52b1fe38e5f74fc4c0e0f9f6db00ee6e10a163e0e7c4c59', 0)
        self.next = 0
        self.chars = ''
        self.done = 0
        self.verified = False
        self.phase = 'invite'
        self.expected = []
        self.mismatch = None
        self.retry = False

    def drain(self, now, controller):
        # Continuer de servir les lectures IN pendant le repos du primaire.
        if controller.device.pending and not controller.used:
            controller.poll()
            self.next = now+.18

    def step(self, now, controller, vm):
        dev = controller.device
        # Espacer les frappes, jamais le relâchement. Une attente hôte peut
        # dépasser le délai de répétition de Windows après un WFI.
        if not dev.pending and now < self.next:
            return False
        require(dev.config and {1, 2, 34} <= dev.descriptors and 3 in controller.ep,
                f'clavier USB non initialisé, descripteurs {dev.descriptors}')
        if controller.used:
            return False
        if dev.pending:
            self.drain(now, controller)
            return False
        self.next = now+.18
        if self.chars:
            key = usage(self.chars[0])
            self.chars = self.chars[1:]
            self.expected.extend([key, 0])
            dev.queue(key)
            controller.poll()
            return False
        screen = self.screen
        target = (self.lines if self.phase in ('saisie', 'faute') else
                  self.lines+[(20, screen.PROMPT)])
        frame = surface(vm)
        if not screen.matches(frame, target):
            self.next = now+.5
            if self.phase == 'invite':
                return False
            if self.mismatch is None:
                self.mismatch = now
            elapsed = now-self.mismatch
            require(elapsed < 45, f'USB, écran non confirmé pendant 45 s en phase {self.phase}')
            if self.phase == 'saisie' and not self.retry and elapsed >= 5:
                length = repeated_keys(frame, target)
                if length:
                    print('USB, répétition visible, effacement de', length, 'caractères', flush=True)
                    self.retry = True
                    self.mismatch = None
                    self.chars = '\b'*length
                    self.lines.pop()
                    self.phase = 'effacement'
            return False
        self.mismatch = None
        if self.phase == 'effacement':
            print('USB, invite vide vérifiée avant nouvelle frappe', flush=True)
            self.lines.append((20+len(self.cmd), self.choices[self.cmd][0]))
            self.chars = self.cmd
            self.phase = 'saisie'
            return False
        if self.phase == 'faute':
            print('USB, vev visible avant Retour arrière', flush=True)
            self.chars = '\br'
            self.lines[-1] = (23, self.choices['ver'][0])
            self.phase = 'saisie'
            return False
        if self.phase == 'saisie':
            print('USB, saisie visible', self.cmd, flush=True)
            _, answer, rendered, gap = self.choices[self.cmd]
            self.lines.extend([None]*gap+[(len(answer), rendered), None])
            self.chars = '\n'
            self.phase = 'réponse'
            return False
        if self.phase == 'réponse':
            print('USB, réponse visible', self.choices[self.cmd][1], flush=True)
            self.done += 1
            self.phase = 'invite'
        self.cmd = (next(self.commands, None) if self.reader is None else
                    self.reader.poll(self.done, self.choices))
        if self.cmd == '':
            return False
        if self.cmd is None:
            require(dev.delivered == self.expected and not any(dev.current),
                    'rapports clavier incomplets')
            require(self.done > 0 if self.reader is not None else self.done == len(screen.EXPECTED),
                    'session USB vide ou incomplète')
            self.verified = True
            return True
        self.retry = False
        if self.cmd == ':corriger':
            self.cmd = 'ver'
            self.chars = 'vev'
            self.lines.append((23, screen.TYPO))
            self.phase = 'faute'
            return False
        self.chars = self.cmd
        self.lines.append((20+len(self.cmd), self.choices[self.cmd][0]))
        self.phase = 'saisie'
        return False


class Bus:
    """Traduire seulement les deux banques RAM de la VM, jamais le MMIO."""
    def __init__(self, vm):
        self.vm = vm
        self.masked = True
        self.raised = False
        self.acks = 0

    def address(self, addr, length):
        require(0 < length <= 65536, 'taille DMA')
        if LOW <= addr <= LOW_END-length:
            return BACKING + addr-LOW
        require(RAM <= addr <= END-length, f'DMA hors RAM {addr:#x} + {length}')
        return addr

    def mem_read(self, addr, length):
        return self.vm.mem_read(self.address(addr, length), length)

    def mem_write(self, addr, buf):
        self.vm.mem_write(self.address(addr, len(buf)), bytes(buf))

    def event(self, level):
        self.raised = level
        irq.LINE(self.vm._uch, int(level and not self.masked))

    def ack(self, vm, off, size, user):
        require(off == 0x100 and size == 4, 'lecture AIC hors profil')
        if not self.raised or self.masked:
            return 0
        self.acks += 1
        if self.acks <= 48:
            print('Acquittement AIC USB', self.acks, flush=True)
        self.masked = True
        irq.LINE(vm._uch, 0)
        return (1 << 16) | 857

    def mask(self, vm, off, size, value, user):
        reg = off - 4*(857//32)
        require(reg in (0x200, 0x400) and size == 4 and value == 1 << (857 % 32),
                'écriture AIC hors profil')
        self.masked = reg == 0x200
        self.event(self.raised)


def with_usb(base, interactive=False):
    def site(addr):
        return addr-4 if 0x44698 <= addr < 0x79000 else addr

    class USB(base):
        usb = True
        spi = 857
        profile = replace(base.profile, manifest='audit/t6040-winpe-usb.sha256',
                          begin=0x8fc90, end=0x951f8,
                          **{k: site(getattr(base.profile, k)) for k in
                             ('relocate', 'compute', 'snapshot', 'alloc', 'debug', 'kick')})
        init_sites = tuple(map(site, base.init_sites))

        def trace(self, vm, pc, size, user):
            if pc == irq.HOST+0x7480:
                self.vector_count += 1
                if self.vector_count <= 4:
                    print('Vecteur IRQ EL2', self.vector_count, 'masque', self.bus.masked,
                          'niveau', self.bus.raised, flush=True)
                require(self.vector_count <= self.bus.acks+2, 'IRQ EL2 répétée sans lecture AIC')
            return super().trace(vm, pc, size, user)

        def usb_status(self):
            k = self.keyboard
            print('USB, port', hex(k.reg[PORT]), 'événements en attente', k.used,
                  'IRQ', self.vector_count, 'AIC', self.bus.acks, 'EOIR', self.eoir[857],
                  'descripteurs', sorted(k.device.descriptors), 'EP', sorted(k.ep),
                  'rapports', len(k.device.delivered), flush=True)

        def build(self):
            super().build()
            self.map(BASE, BASE, 0x100000)
            require(self.snapshot() == self.maps, 'fenêtre xHCI')
            vm = self.vm
            self.session = Commands(Input() if interactive else None)
            self.bus = Bus(vm)
            self.vector_count = 0
            self.keyboard = Keyboard(self.bus, LOW, END, self.bus.event, attached=True)
            vm.mmio_map(BASE, 0x100000, self.keyboard.read, None, self.keyboard.write, None)
            # Un accès AIC doit acquitter la source même après le changement
            # de contexte mémoire de Windows. Réserver une page MMIO à EL2.
            vm.mem_unmap(irq.MMIO, 0x4000)
            vm.mmio_map(irq.MMIO, 0x4000, self.bus.ack, None, self.bus.mask, None)

    return USB
