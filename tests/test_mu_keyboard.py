"""Clavier USB sur RAM synthétique, sans image Microsoft ni moteur d'émulation."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import mu_keyboard as k
import mu_xhci as x


class Reports(unittest.TestCase):
    def setUp(self):
        self.dev = k.HID()

    def control(self, typ, code, value, size, data=b''):
        return self.dev.control(struct.pack('<BBHHH', typ, code, value, 0, size), data)

    def test_descriptor_lengths(self):
        self.assertEqual(self.control(128, 6, 0x100, 8), k.DEVICE[:8])
        self.assertFalse(self.dev.descriptors)
        device = self.control(128, 6, 0x100, 64)
        self.assertEqual(device[0], len(device))
        config = self.control(128, 6, 0x200, 255)
        self.assertEqual(len(config), int.from_bytes(config[2:4], 'little'))
        self.assertEqual(config[14:17], bytes((3, 1, 1)))
        self.assertEqual(config[27:], bytes((7, 5, 0x81, 3, 8, 0, 10)))
        hid = self.control(129, 6, 0x2100, 9)
        self.assertEqual(hid, config[18:27])
        report = self.control(129, 6, 0x2200, 256)
        self.assertEqual(len(report), int.from_bytes(hid[7:], 'little'))
        self.assertEqual(report[0:6], bytes.fromhex('05010906a101'))
        self.assertEqual(report[-1], 192)
        self.assertEqual(self.dev.descriptors, {1, 2, 33, 34})

    def test_stall(self):
        for req in [(128, 6, 0x2200, 63), (129, 6, 0x2201, 63), (0, 9, 2, 0),
                    (33, 11, 2, 0), (33, 9, 0x200, 1)]:
            self.assertIsNone(self.control(*req))
        self.assertEqual(self.dev.config, 0)

    def test_class_requests(self):
        self.assertEqual(self.control(33, 11, 0, 0), b'')
        self.assertEqual(self.control(161, 3, 0, 1), b'\0')
        self.assertEqual(self.control(33, 10, 0x800, 0), b'')
        self.assertEqual(self.control(161, 2, 0, 1), b'\x08')
        self.assertEqual(self.control(33, 9, 0x200, 1, b'\x02'), b'')
        self.assertEqual(self.dev.leds, 2)

    def test_press_and_release(self):
        with self.assertRaises(ValueError):
            self.dev.queue(25)
        self.control(0, 9, 1, 0)
        self.dev.queue(25)
        with self.assertRaises(ValueError):
            self.dev.queue(8)
        self.assertEqual(list(self.dev.pending), [b'\0\0\x19'+bytes(5), bytes(8)])


class Transfers(unittest.TestCase):
    def setUp(self):
        self.start(attached=True)

    def start(self, *, attached):
        self.buf = bytearray(16384)
        self.transitions = []
        self.hc = k.Keyboard(self, 0x400, len(self.buf), self.transitions.append, attached=attached)
        self.hc.trace = lambda *a: None
        self.put(0x400, 0x800, 16, 0)
        self.write(x.CRCR, 0x1001)
        self.write(x.ERSTSZ, 1)
        self.write(x.ERSTBA, 0x400)
        self.write(x.ERDP, 0x808)
        self.write(k.CONFIG, 1)
        self.write(k.DCBAAP, 0x500)
        self.write(x.IMAN, 2)
        self.write(x.CMD, 5)

    def mem_read(self, addr, length):
        self.assertTrue(0x400 <= addr <= len(self.buf)-length)
        return self.buf[addr:addr+length]

    def mem_write(self, addr, data):
        self.assertTrue(0x400 <= addr <= len(self.buf)-len(data))
        self.buf[addr:addr+len(data)] = data

    def put(self, addr, param, status, flags):
        self.mem_write(addr, k.TRB.pack(param, status, flags))

    def write(self, off, value):
        self.hc.write(None, off, 4, value, None)

    def consume(self, i, kind):
        addr, status, ctrl = k.TRB.unpack(self.mem_read(0x800+16*i, 16))
        self.assertEqual((ctrl >> 10 & 63, status >> 24), (kind, 1))
        self.write(x.STS, 24)
        self.write(x.IMAN, 3)
        self.write(x.ERDP, 0x818+16*i)
        return addr

    def test_connect_after_start(self):
        self.start(attached=False)
        self.assertEqual(self.hc.reg[k.PORT] & 3, 0)
        self.assertFalse(self.hc.used)
        self.hc.connect()
        self.assertEqual(self.hc.reg[k.PORT] & 0x20003, 0x20001)
        self.assertEqual(self.consume(0, 34), 1 << 24)
        with self.assertRaises(ValueError):
            self.hc.connect()
        self.write(k.PORT, 0x20200)
        self.write(k.PORT, 0x210)
        self.consume(1, 34)
        self.write(k.PORT, 0x200200)
        self.write(k.PORT, 0x202)
        self.assertEqual(self.hc.reg[k.PORT] & 0x40003, 0x40001)
        self.assertEqual(self.consume(2, 34), 1 << 24)
        self.write(k.PORT, 0x40200)
        self.write(k.PORT, 0x210)
        self.assertEqual(self.hc.reg[k.PORT] & 3, 3)
        self.consume(3, 34)

    def test_prepare_ep0_before_port_reset(self):
        self.consume(0, 34)
        self.mem_write(0x508, struct.pack('<Q', 0x2000))
        self.mem_write(0x1804, struct.pack('<I', 3))
        self.mem_write(0x1826, b'\x01')
        self.mem_write(0x1844, struct.pack('<IQ', 64 << 16 | 32, 0x2201))
        with self.assertRaises(ValueError):
            self.hc.context(11, 0x1800, 0)
        self.hc.context(11, 0x1800, 512)
        self.assertIn(1, self.hc.ep)
        self.assertEqual(self.mem_read(0x200c, 4), struct.pack('<I', 1 << 27))
        self.write(k.PORT, 0x210)
        self.consume(1, 34)
        self.hc.context(11, 0x1800, 0)
        self.assertEqual(self.mem_read(0x200c, 4), struct.pack('<I', 2 << 27 | 1))

    def test_control_ring(self):
        self.assertEqual(self.consume(0, 34), 1 << 24)
        self.write(k.PORT, 0x210)
        self.assertEqual(self.consume(1, 34), 1 << 24)
        self.put(0x1000, 0, 0, 9 << 10 | 1)
        self.write(x.DOORBELL, 0)
        self.assertEqual(self.consume(2, 33), 0x1000)
        self.mem_write(0x508, struct.pack('<Q', 0x2000))
        self.mem_write(0x1804, struct.pack('<I', 3))
        self.mem_write(0x1826, b'\x01')
        self.mem_write(0x1844, struct.pack('<IQ', 64 << 16 | 32, 0x2201))
        self.put(0x1010, 0x1800, 0, 11 << 10 | 1 << 24 | 1)
        self.write(x.DOORBELL, 0)
        self.assertEqual(self.consume(3, 33), 0x1010)
        self.put(0x2200, 0x003f000022000681, 8, (2 << 10) | 65 | (3 << 16))
        self.put(0x2210, 0x2800, 63, 3 << 10 | 65537)
        self.put(0x2220, 0, 0, 4 << 10 | 33)
        self.write(x.DOORBELL+4, 1)
        self.assertEqual(self.consume(4, 32), 0x2220)
        self.assertEqual(self.mem_read(0x2800, 63), k.REPORT)
        self.assertEqual(self.transitions, [True, False]*5)

    def test_ep0_separate_completions(self):
        self.consume(0, 34)
        self.hc.out = 0x2000
        self.hc.ep[1] = k.Ring(self, 0x2201)
        self.put(0x2200, 0x0040000001000680, 8, 2 << 10 | 65 | 3 << 16)
        self.put(0x2210, 0x2800, 64, 3 << 10 | 65553)
        self.put(0x2220, 0x2345, 0, 7 << 10 | 33)
        self.put(0x2230, 0, 0, 4 << 10 | 17)
        self.put(0x2240, 0x2346, 0, 7 << 10 | 33)
        self.write(x.DOORBELL+4, 1)
        self.assertEqual(self.mem_read(0x2800, 18), k.DEVICE)
        self.assertEqual(self.hc.used, 2)
        ctrl = 32 << 10 | 1 << 16 | 1 << 24 | 5
        self.assertEqual(k.TRB.unpack(self.mem_read(0x810, 16)), (0x2345, 13 << 24 | 18, ctrl))
        self.assertEqual(k.TRB.unpack(self.mem_read(0x820, 16)), (0x2346, 1 << 24, ctrl))

    def test_ep0_bad_direction(self):
        self.consume(0, 34)
        self.hc.out = 0x2000
        self.hc.ep[1] = k.Ring(self, 0x2201)
        self.put(0x2200, 0x0040000001000680, 8, 2 << 10 | 65 | 3 << 16)
        self.put(0x2210, 0x2800, 64, 3 << 10 | 1)
        with self.assertRaises(ValueError):
            self.write(x.DOORBELL+4, 1)
        self.assertFalse(self.hc.used)
        self.assertEqual(self.mem_read(0x2800, 64), bytes(64))

    def test_input_with_event_data(self):
        self.consume(0, 34)
        self.hc.out = 0x2000
        self.hc.ep[3] = k.Ring(self, 0x2201)
        self.hc.device.config = 1
        self.put(0x2200, 0x2800, 8, 1 << 10 | 17)
        self.put(0x2210, 0x98765, 0, 7 << 10 | 33)
        self.write(x.DOORBELL+4, 3)
        self.assertFalse(self.hc.used)
        self.hc.device.queue(25)
        self.hc.poll()
        self.assertEqual(self.consume(1, 32), 0x98765)
        self.assertEqual(self.mem_read(0x2800, 8), b'\0\0\x19'+bytes(5))
        self.put(0x2220, 0x2800, 8, 1 << 10 | 33)
        self.write(x.DOORBELL+4, 3)
        self.assertEqual(self.consume(2, 32), 0x2220)
        self.assertEqual(self.mem_read(0x2800, 8), bytes(8))

    def test_input_across_event_ring_wraps(self):
        # Rejouer les 22 appuis et relâchements des trois commandes.
        self.consume(0, 34)
        self.hc.out = 0x2000
        self.hc.ep[3] = k.Ring(self, 0x2201)
        self.hc.device.config = 1
        keys = [25, 8, 21, 40, 6, 7, 40, 8, 6, 11, 18, 44, 23, 8, 22, 23,
                44, 35, 39, 33, 39, 40]
        for i, key in enumerate(keys):
            self.hc.device.queue(key)
            for j, expected in enumerate([key, 0]):
                n = 2*i+j
                trb = 0x2200 + 32*n
                self.put(trb, 0x3000, 8, 1 << 10 | 17)
                self.put(trb+16, 0x9000+n, 0, 7 << 10 | 33)
                self.write(x.DOORBELL+4, 3)
                self.assertEqual(self.hc.used, 1)
                self.assertEqual(self.mem_read(0x3000, 8), bytes([0, 0, expected])+bytes(5))
                event = (n+1) % 16
                addr, status, flags = k.TRB.unpack(self.mem_read(0x800+16*event, 16))
                cycle = 1 ^ (((n+1)//16) & 1)
                self.assertEqual((addr, status, flags),
                                 (0x9000+n, 1 << 24 | 8, 1 << 24 | 3 << 16 | 32 << 10 | 4 | cycle))
                self.write(x.STS, 8)
                self.write(x.IMAN, 3)
                self.write(x.ERDP, 0x808+16*((event+1) % 16))
        self.assertEqual(self.transitions, [True, False]*45)
        self.assertEqual(self.hc.device.current, bytes(8))
        self.assertFalse(self.hc.used)

    def test_link_cycle(self):
        self.put(0x1800, 0x1810, 0, 6 << 10 | 3)
        self.put(0x1810, 0x2800, 8, 1 << 10)
        self.assertEqual(k.Ring(self, 0x1801).pop()[1], 0x1810)
        self.put(0x1800, 0x1800, 0, 6 << 10 | 1)
        with self.assertRaises(ValueError):
            k.Ring(self, 0x1801).pop()


if __name__ == '__main__':
    unittest.main()
