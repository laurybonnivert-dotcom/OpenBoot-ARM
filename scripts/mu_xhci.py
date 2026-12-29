"""Sous-ensemble xHCI de laboratoire. Une file de commandes, un segment, aucune prise USB."""
import struct

from mu_volume import require

BASE = 0x502280000
CMD, STS, CRCR = 0x40, 0x44, 0x58
IMAN, ERSTSZ, ERSTBA, ERDP = 0x1020, 0x1028, 0x1030, 0x1038
DOORBELL = 0x2000
RUN, RESET, INTE = 1, 2, 4
IP, IE, EHB = 1, 2, 8
NOOP = 23 << 10
COMPLETE = 33 << 10
CAPS = {0: 0x01000040, 4: 0x101, 8: 0, 12: 0, 16: 1,
        20: DOORBELL, 24: 0x1000, 28: 0, 0x48: 1}


class Controller:
    def __init__(self, dma, low, high, line):
        self.dma, self.low, self.high, self.line = dma, low, high, line
        self.level = False
        self.reset()

    def reset(self):
        self.reg = {CMD: 0, STS: 1, IMAN: 0, ERSTSZ: 0, CRCR: 0, ERSTBA: 0, ERDP: 0}
        self.next_cmd = self.producer = self.consumer = self.used = 0
        self.cycle = 1
        self.update()

    def update(self):
        active = bool(self.reg[CMD] & INTE and self.reg[IMAN] == (IP | IE))
        if active != self.level:
            self.level = active
            self.line(active)

    def signal(self):
        self.reg[STS] |= 8
        self.reg[IMAN] |= IP
        self.reg[ERDP] |= EHB
        self.update()

    def span(self, addr, length):
        require(not addr & 63 and self.low <= addr <= self.high-length, 'DMA xHCI hors RAM ou mal aligné')
        return addr, addr+length

    def start(self):
        r = self.reg
        require(r[ERSTSZ] == 1 and r[CRCR] & 63 == 1, 'configuration des anneaux')
        table = self.span(r[ERSTBA], 16)
        base, count, reserved = struct.unpack('<QII', self.dma.mem_read(table[0], 16))
        require(16 <= count <= 4096 and not reserved and r[ERDP] == base, 'segment ERST')
        events = self.span(base, count*16)
        commands = self.span(r[CRCR] & ~63, 16*16)
        areas = sorted((table, events, commands))
        require(all(a[1] <= b[0] for a, b in zip(areas, areas[1:])), 'anneaux superposés')
        self.base, self.count = base, count
        self.next_cmd, self.limit = commands
        r[STS] &= ~1

    def ring(self):
        require(self.reg[CMD] & RUN, 'contrôleur arrêté')
        while self.next_cmd < self.limit:
            addr = self.next_cmd
            param, status, control = struct.unpack('<QII', self.dma.mem_read(addr, 16))
            if not control & 1:
                return
            require((param, status, control) == (0, 0, NOOP | 1), 'TRB non pris en charge')
            require(self.used < self.count-1, 'anneau événement saturé')
            event = struct.pack('<QII', addr, 1 << 24, COMPLETE | self.cycle)
            self.dma.mem_write(self.base+16*self.producer, event)
            self.next_cmd += 16
            self.used += 1
            self.producer = (self.producer+1) % self.count
            if not self.producer:
                self.cycle ^= 1
            if not self.reg[ERDP] & EHB:
                self.signal()

    def dequeue(self, value):
        addr = value & ~EHB
        require(not addr & 15 and self.base <= addr < self.base+16*self.count, 'ERDP invalide')
        index = (addr-self.base)//16
        consumed = (index-self.consumer) % self.count
        require(consumed <= self.used, 'ERDP au-delà des événements produits')
        self.consumer = index
        self.used -= consumed
        busy = self.reg[ERDP] & EHB
        self.reg[ERDP] = addr | (0 if value & EHB else busy)
        if value & EHB and self.used:
            self.signal()

    def read(self, vm, off, size, user):
        require(size == 4 and not off & 3, 'lecture xHCI')
        if off in CAPS:
            return CAPS[off]
        if off-4 in (CRCR, ERSTBA, ERDP):
            return self.reg[off-4] >> 32
        require(off in self.reg, f'lecture xHCI inconnue {off:#x}')
        return self.reg[off] & 0xffffffff

    def write(self, vm, off, size, value, user):
        require(size == 4 and not off & 3, 'écriture xHCI')
        r = self.reg
        if off == CMD:
            if value == RESET:
                require(r[STS] & 1, 'reset en marche')
                self.reset()
                return
            require(not value & ~(RUN | INTE), 'USBCMD inconnu')
            if value & RUN and not r[CMD] & RUN:
                require(not self.next_cmd, 'reset requis avant redémarrage')
                self.start()
            if not value & RUN:
                r[STS] |= 1
            r[CMD] = value
        elif off == STS:
            r[STS] &= ~(value & 8)
        elif off == IMAN:
            r[IMAN] = (value & IE) | (r[IMAN] & IP & ~value)
        elif off == DOORBELL:
            require(value == 0, 'doorbell inattendue')
            self.ring()
        elif off == ERDP and r[CMD] & RUN:
            self.dequeue((r[ERDP] & ~0xffffffff) | value)
        elif off == ERDP+4 and r[CMD] & RUN:
            require(value == r[ERDP] >> 32, 'changement de segment en marche')
        else:
            require(not r[CMD] & RUN, 'reconfiguration en marche')
            if off == ERSTSZ:
                r[off] = value
            elif off in (CRCR, ERSTBA, ERDP):
                r[off] = (r[off] & ~0xffffffff) | value
            elif off-4 in (CRCR, ERSTBA, ERDP):
                r[off-4] = (value << 32) | (r[off-4] & 0xffffffff)
            else:
                raise ValueError(f'écriture xHCI inconnue {off:#x}')
        self.update()
