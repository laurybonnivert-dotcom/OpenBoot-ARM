"""Clavier USB de démarrage, un port pleine vitesse, aucune entrée physique."""
from collections import deque
import struct
import time

import mu_xhci as x
from mu_volume import require

# Format de démarrage HID. Huit modificateurs, octet réservé et six usages.
# Sortie de cinq voyants, puis trois bits de bourrage.
REPORT = bytes.fromhex("""
    05 01 09 06 a1 01 05 07 19 e0 29 e7 15 00 25 01 75 01 95 08 81 02
    95 01 75 08 81 01 05 08 19 01 29 05 95 05 75 01 91 02
    95 01 75 03 91 01 05 07 19 00 29 65 15 00 25 65 75 08 95 06 81 00 c0
""")
DEVICE = bytes.fromhex('12 01 00 02 00 00 00 40 fe ca 40 60 00 01 00 00 00 01')
HID = bytes.fromhex('09 21 11 01 00 01 22') + struct.pack('<H', len(REPORT))
CONFIGURATION = (bytes.fromhex('09 02 22 00 01 01 00 80 32 09 04 00 00 01 03 01 01 00')
                 + HID + bytes.fromhex('07 05 81 03 08 00 0a'))
DESCRIPTORS = {(0x80, 1): DEVICE, (0x80, 2): CONFIGURATION,
               (0x81, 0x21): HID, (0x81, 0x22): REPORT}
PORT, DCBAAP, CONFIG, IMOD = 0x440, 0x70, 0x78, 0x1024
CAPS = {**x.CAPS, 4: 0x01000101, 16: 0x00400001, 0x100: 0x02000002,
        0x104: 0x20425355, 0x108: 0x101, 0x10c: 0}
TRB = struct.Struct('<QII')


class HID:
    def __init__(self):
        self.config = self.leds = self.idle = 0
        self.protocol = 1
        self.descriptors = set()
        self.pending = deque()
        self.current = bytes(8)
        self.delivered = []

    def control(self, packet, output=b''):
        typ, request, val, index, length = struct.unpack('<BBHHH', packet)
        if request == 6 and not index and not val & 255:
            desc = DESCRIPTORS.get((typ, val >> 8))
            if desc is not None:
                if length >= len(desc):
                    self.descriptors.add(val >> 8)
                return desc[:length]
        if index:
            return None
        if typ == 0 and request == 9 and val in (0, 1) and not length:
            self.config = val
        elif typ == 0x80 and request == 8 and length == 1:
            return bytes([self.config])
        elif typ in (0x80, 0x81) and request == 0 and length == 2:
            return bytes(2)
        elif typ == 0xa1 and request == 1 and val == 0x100:
            return self.current[:length]
        elif typ == 0xa1 and request in (2, 3) and length == 1:
            return bytes([self.idle if request == 2 else self.protocol])
        elif typ == 0x21 and request == 9 and val == 0x200 and length == len(output) == 1:
            self.leds = output[0] & 31
        elif typ == 0x21 and request == 10 and not val & 255 and not length:
            self.idle = val >> 8
        elif typ == 0x21 and request == 11 and val in (0, 1) and not length:
            self.protocol = val
        else:
            return None  # STALL sur les requêtes inconnues.
        return b''

    def queue(self, usage):
        require(self.config and not self.pending and 4 <= usage <= 0x65, 'clavier indisponible')
        self.pending.extend((bytes([0, 0, usage])+bytes(5), bytes(8)))


class Ring:
    """Lire les TRB possédés par le contrôleur, en suivant les liens bornés."""
    def __init__(self, dma, ptr):
        require(not ptr & 14 and ptr & ~15, 'adresse de file')
        self.dma = dma
        self.ptr = ptr & ~15
        self.cycle = ptr & 1

    def pop(self):
        for _ in range(16):
            addr = self.ptr
            param, status, flags = TRB.unpack(self.dma.mem_read(addr, 16))
            if flags & 1 != self.cycle:
                return None
            kind = flags >> 10 & 63
            if kind != 6:
                self.ptr += 16
                return kind, addr, param, status, flags
            require(param and not param & 15, 'lien TRB non aligné')
            self.ptr = param
            self.cycle ^= flags >> 1 & 1
        raise ValueError('boucle de liens TRB')


class Keyboard(x.Controller):
    def __init__(self, dma, low, high, line, *, attached=True):
        self.attached = attached
        super().__init__(dma, low, high, line)

    def connect(self):
        require(not self.attached and self.reg[x.CMD] & x.RUN, 'port USB indisponible')
        self.attached = True
        self.reg[PORT] = 0x206a1
        self.reg[x.STS] |= 16
        self.event(1 << 24, 0, 34 << 10)
        self.trace('branchement virtuel')

    def reset(self):
        super().reset()
        self.reg.update({PORT: 0x206a1 if self.attached else 0x2a0, DCBAAP: 0, CONFIG: 0, IMOD: 0, 0x54: 0,
                         0x444: 0, 0x448: 0, 0x44c: 0})
        self.device = HID()
        self.enabled = False
        self.out = 0
        self.ep = {}
        self.reads = set()
        self.trace_count = 0

    def trace(self, *args):
        if self.trace_count < 230:
            print('XHC1', *args, flush=True)
            self.trace_count += 1

    def read(self, vm, off, size, user):
        require(size in (1, 2, 4, 8) and off % size == 0, 'lecture xHCI')
        if off not in self.reads:
            self.reads.add(off)
            self.trace('lecture', hex(off), size)
        if size == 8:
            return self.read(vm, off, 4, user) | self.read(vm, off+4, 4, user) << 32
        if off == 0x1000:
            return int(time.monotonic()*8000) & 0x3fff
        if off & ~3 in CAPS:
            return (CAPS[off & ~3] >> (8*(off % 4))) & ((1 << (size*8))-1)
        if off == DCBAAP+4:
            return self.reg[DCBAAP] >> 32
        return super().read(vm, off, size, user)

    def write(self, vm, off, size, value, user):
        require(size in (4, 8) and off % size == 0, 'écriture xHCI')
        if size == 8:
            self.write(vm, off, 4, value & 0xffffffff, user)
            self.write(vm, off+4, 4, value >> 32, user)
            return
        if off not in (x.ERDP, x.ERDP+4, x.STS, x.IMAN):
            self.trace('écriture', hex(off), hex(value))
        if off in (IMOD, CONFIG, 0x54, 0x444, 0x448):
            self.reg[off] = value
        elif off in (DCBAAP, DCBAAP+4):
            shift = 8*(off-DCBAAP)
            self.reg[DCBAAP] = self.reg[DCBAAP] & ~(0xffffffff << shift) | (value << shift)
        elif off == PORT:
            self.reg[PORT] &= ~(value & 0xfe0000)
            if value & 2 and self.reg[PORT] & 2:
                self.reg[PORT] = 0x40681
                self.reg[x.STS] |= 16
                self.event(1 << 24, 0, 34 << 10)
            if value & 16 and self.attached:
                self.device = HID()
                self.reg[PORT] = 0x200603
                self.reg[x.STS] |= 16
                self.event(1 << 24, 0, 34 << 10)
        elif off == x.DOORBELL+4:
            require(self.reg[x.CMD] & x.RUN and value in self.ep, 'endpoint inactif')
            if value == 1:
                self.control()
            elif value == 3:
                self.poll()
        else:
            if off == x.CMD:
                value &= 7
            if off == x.STS:
                self.reg[x.STS] &= ~(value & 16)
            super().write(vm, off, size, value, user)
            if off == x.CMD and value & 1 and self.announce:
                self.announce = False
                self.reg[x.STS] |= 16
                self.event(1 << 24, 0, 34 << 10)

    def start(self):
        # EHB est un acquittement W1C, y compris à la première écriture de Windows.
        self.reg[x.ERDP] &= ~x.EHB
        super().start()
        self.commands = Ring(self.dma, self.reg[x.CRCR])
        self.announce = bool(self.reg[PORT] & (1 << 17))

    def event(self, address, residual, flags, code=1):
        require(self.reg[x.CMD] & x.RUN and self.used < self.count-1, 'file événement indisponible')
        self.dma.mem_write(self.base+16*self.producer,
                           TRB.pack(address, (code << 24) | residual, flags | self.cycle))
        self.used += 1
        self.producer = (self.producer+1) % self.count
        if not self.producer:
            self.cycle ^= 1
        if not self.reg[x.ERDP] & x.EHB:
            self.signal()

    def ring(self):
        require(self.reg[x.CMD] & x.RUN, 'contrôleur arrêté')
        for _ in range(256):
            entry = self.commands.pop()
            if entry is None:
                return
            kind, addr, param, _, flags = entry
            slot = flags >> 24
            self.trace('commande', kind, 'slot', slot)
            code = 1
            if kind == 9:
                if self.enabled or not self.reg[CONFIG] & 255:
                    code = 9
                else:
                    self.enabled = True
                    slot = 1
            elif kind == 23:
                pass
            elif not self.enabled or slot != 1:
                code = 11
            elif kind == 10:
                self.enabled = False
                self.ep.clear()
                self.out = 0
            elif kind in (11, 12, 13):
                self.context(kind, param, flags)
            elif kind == 17:
                self.ep.clear()
                self.device = HID()
            elif kind in (14, 15, 16):
                ep = flags >> 16 & 31
                require(ep in self.ep, 'endpoint inconnu')
                if kind == 16:
                    self.ep[ep] = Ring(self.dma, param)
                    self.save(ep)
                self.dma.mem_write(self.out+32*ep, bytes([3]))
            else:
                raise ValueError(f'commande inconnue {kind}')
            self.event(addr, 0, x.COMPLETE | slot << 24, code)
        raise ValueError('trop de commandes USB')

    def context(self, kind, param, flags):
        require(param and not param & 15, 'contexte entrant')
        drop, add = struct.unpack('<II', self.dma.mem_read(param, 8))
        require(not (drop | add) & ~11, 'endpoint hors clavier')
        if kind == 11:
            # Avec BSR, Windows prépare EP0 avant le reset du port USB 2.
            # Seule la commande sans BSR attribue une adresse au périphérique.
            require(add & 3 == 3 and self.attached and
                    (flags & 512 or self.reg[PORT] & 2), 'adressage avant reset')
            self.out = int.from_bytes(self.dma.mem_read(self.reg[DCBAAP]+8, 8), 'little')
            require(self.out and not self.out & 63, 'contexte sortant')
        require(self.out, 'commande avant adressage')
        if add & 1:
            slot = bytearray(self.dma.mem_read(param+32, 32))
            if kind == 11:
                require(slot[6] == 1, 'port USB inconnu')
            if kind == 13:
                slot[12:16] = self.dma.mem_read(self.out+12, 4)
            else:
                state = 3 if kind == 12 else (1 if flags & 512 else 2)
                struct.pack_into('<I', slot, 12, state << 27 | int(state != 1))
            self.dma.mem_write(self.out, bytes(slot))
        for ep in (1, 3):
            if drop & (1 << ep):
                self.ep.pop(ep, None)
                self.dma.mem_write(self.out+32*ep, bytes(32))
            if add & (1 << ep):
                context = bytearray(self.dma.mem_read(param+32*(ep+1), 32))
                if kind == 13:
                    require(ep in self.ep, 'évaluation avant initialisation')
                    self.dma.mem_write(self.out+32*ep+6, bytes(context[6:8]))
                    continue
                require((context[4] >> 3 & 7) == (4 if ep == 1 else 7), 'type endpoint')
                self.ep[ep] = Ring(self.dma, int.from_bytes(context[8:16], 'little'))
                context[0] = 1
                self.dma.mem_write(self.out+32*ep, bytes(context))

    def save(self, ep):
        ring = self.ep[ep]
        self.dma.mem_write(self.out+32*ep+8, struct.pack('<Q', ring.ptr | ring.cycle))

    def complete(self, ep, trb, length, residual=0, code=1):
        kind, addr, param, _, flags = trb
        self.save(ep)
        if flags & 32 or code != 1:
            control = (32 << 10) | (ep << 16) | (1 << 24)
            if kind == 7:
                self.event(param, length, control | 4, code)
            else:
                self.event(addr, residual, control, code)

    def control(self):
        ring = self.ep[1]
        setup = ring.pop()
        require(setup and setup[0] == 2 and setup[4] & 64 and setup[3] & 0x1ffff == 8,
                'setup EP0')
        packet = setup[2].to_bytes(8, 'little')
        length = int.from_bytes(packet[6:], 'little')
        self.trace('EP0', packet.hex())
        data = ring.pop() if length else None
        output = b''
        if length:
            require(data and data[0] == 3 and length <= data[3] & 0x1ffff and
                    bool(packet[0] & 128) == bool(data[4] & 65536), 'données EP0')
            if not packet[0] & 128:
                output = (data[2].to_bytes(8, 'little')[:length] if data[4] & 64 else
                          bytes(self.dma.mem_read(data[2], length)))
        response = self.device.control(packet, output)
        last = ring.pop()
        # Windows peut terminer séparément les TD de données et de statut.
        marker = None
        if data and last and last[0] == 7:
            marker, last = last, ring.pop()
        require(last and last[0] == 4, f'statut EP0 absent, type {last and last[0]}')
        status_event = ring.pop() if last[4] & 16 else None
        require(not last[4] & 16 or status_event and status_event[0] == 7, 'Event Data EP0')
        self.trace('TRB EP0', [(t[0], hex(t[4])) for t in
                              (setup, data, marker, last, status_event) if t])
        if response is None:
            self.complete(1, data or last, 0, length, 6)
            return
        actual = len(response) if packet[0] & 128 else length
        if data:
            if packet[0] & 128:
                require(not data[4] & 64 and actual <= length, 'tampon IN')
                if actual:
                    self.dma.mem_write(data[2], response)
            short = actual < length
            if data[4] & 32 or short and data[4] & 4:
                self.complete(1, data, actual, length-actual, 13 if short else 1)
            elif marker:
                self.complete(1, marker, actual, 0, 13 if short else 1)
        self.complete(1, last, 0)
        if status_event:
            self.complete(1, status_event, 0 if marker else actual)

    def poll(self):
        if not (self.device.config and self.device.pending and 3 in self.ep):
            return
        if not self.reg[x.CMD] & x.RUN or self.used:
            return
        ring = self.ep[3]
        transfer = ring.pop()
        if not transfer:
            return
        kind, addr, buffer, length, flags = transfer
        length &= 0x1ffff
        require(kind == 1 and length >= 8 and not flags & 64, 'transfert clavier IN')
        report = self.device.pending.popleft()
        self.dma.mem_write(buffer, report)
        self.device.current = report
        self.device.delivered.append(report[2])
        self.complete(3, transfer, 8, length-8, 13 if length > 8 and flags & 4 else 1)
        if flags & 16:
            event = ring.pop()
            require(event and event[0] == 7, 'Event Data clavier')
            self.complete(3, event, 8)
