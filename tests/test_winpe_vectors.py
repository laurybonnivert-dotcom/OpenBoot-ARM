"""Vecteurs synchrones EL1 du moteur WinPE sur une charge AArch64 synthétique."""
from pathlib import Path
import signal
import struct
import sys
import tempfile
import unittest

from test_winpe_init import DIST, HPFAR_EL2, ITS, REDIST, Kernel, VI, fault_ipa
from test_winpe_init import pending_timer, enabled_cpus, process_image, sac_status, service_name, single_cpu
from mu_boot import END, RAM, arm, platform_vm, uni
from mu_console import PC, PS
from mu_handoff import HOST, RESULT, call, load_host, relocate
from mu_stage2 import BACKING, HCR, LOW
from mu_start import X0
from test_psci_timer import run_bounded
from winpe_console import LabStop
from winpe_terminal import REPLY, TAG, attach

REF = Path(sys.argv.pop(1))
VBAR = LOW+4096
ERET = 0xd69f03e0
# MRS X1, ELR_EL1 / ADD X1, X1, #4 / MSR ELR_EL1, X1 / ERET
NEXT = (0xd5384021, 0x91001021, 0xd5184021, ERET)


class USBTransport(unittest.TestCase):
    def test_guest_dma_bounds(self):
        from winpe_usb import Bus, LOW_END
        from mu_xhci import BASE
        dma = Bus(None)
        self.assertEqual(dma.address(LOW, 1), BACKING)
        self.assertEqual(dma.address(LOW_END-8, 8), BACKING+LOW_END-LOW-8)
        self.assertEqual(dma.address(RAM, 64), RAM)
        self.assertEqual(dma.address(END-1, 1), END-1)
        for addr, length in [(LOW-1, 8), (LOW_END-7, 8), (END-7, 8),
                             (BASE, 4), (RAM, 0), (RAM, 65537)]:
            with self.subTest(addr=addr, length=length), self.assertRaises(ValueError):
                dma.address(addr, length)

    def test_irq_level_and_mask(self):
        from unittest.mock import Mock, patch
        from winpe_usb import Bus, irq
        vm = Mock()
        bus = Bus(vm)
        offset, bit = 4*(857//32), 1 << (857 % 32)
        with patch.object(irq, 'LINE') as line:
            bus.event(True)
            line.assert_called_with(vm._uch, 0)
            self.assertEqual(bus.ack(vm, 0x100, 4, None), 0)
            bus.mask(vm, 0x400+offset, 4, bit, None)
            line.assert_called_with(vm._uch, 1)
            self.assertEqual(bus.ack(vm, 0x100, 4, None), 65536+857)
            line.assert_called_with(vm._uch, 0)
            self.assertEqual(bus.ack(vm, 0x100, 4, None), 0)
            bus.mask(vm, 0x400+offset, 4, bit, None)
            line.assert_called_with(vm._uch, 1)
            bus.event(False)
            line.assert_called_with(vm._uch, 0)
            self.assertEqual(bus.ack(vm, 0x100, 4, None), 0)
            self.assertEqual(bus.acks, 1)
            with self.assertRaises(ValueError):
                bus.mask(vm, 0x200+offset, 4, bit << 1, None)

    def test_no_keys_before_enumeration(self):
        from winpe_usb import Commands, Keyboard
        for descriptors, configured, endpoint in [({1, 2}, 1, True),
                                                  ({1, 2, 34}, 0, True),
                                                  ({1, 2, 34}, 1, False)]:
            hc = Keyboard(None, 0, 0, lambda level: None)
            hc.device.descriptors = descriptors
            hc.device.config = configured
            if endpoint:
                hc.ep[3] = None
            with self.assertRaises(ValueError):
                Commands().step(1, hc, None)
            self.assertFalse(hc.device.pending)

    def test_release_does_not_wait_for_next_character(self):
        from winpe_usb import Commands, Keyboard
        hc = Keyboard(None, 0, 0, lambda level: None)
        hc.device.descriptors = {1, 2, 34}
        hc.device.config = 1
        hc.ep[3] = None

        def drain():
            hc.device.delivered.append(hc.device.pending.popleft()[2])

        hc.poll = drain
        session = Commands()
        session.chars = 've'
        session.step(0, hc, None)
        hc.used = 1
        session.step(.001, hc, None)
        self.assertEqual(hc.device.delivered, [25])
        hc.used = 0
        session.step(.002, hc, None)
        self.assertEqual(hc.device.delivered, [25, 0])
        session.step(.12, hc, None)
        self.assertEqual(hc.device.delivered, [25, 0])
        session.step(.21, hc, None)
        session.step(.22, hc, None)
        self.assertEqual(hc.device.delivered, [25, 0, 8, 0])

    def test_release_between_primary_ticks(self):
        from unittest.mock import Mock
        from winpe_usb import Commands, Keyboard
        hc = Keyboard(None, 0, 0, lambda level: None)
        hc.device.config = 1
        hc.device.queue(25)
        hc.device.pending.popleft()
        hc.poll = Mock(side_effect=hc.device.pending.popleft)
        session = Commands()
        hc.used = 1
        session.drain(.01, hc)
        hc.poll.assert_not_called()
        hc.used = 0
        session.drain(.02, hc)
        session.drain(.03, hc)
        hc.poll.assert_called_once()
        self.assertAlmostEqual(session.next, .20)

    def test_doubled_cells(self):
        from hashlib import sha256
        import winpe_hid as h
        from winpe_usb import repeated_keys

        def glyphs(text):
            return b''.join(bytes([ord(c)])*24 for c in text)

        line = 'p'*20+'dir /b cmd.exe'
        target = [(len(line), sha256(glyphs(line)*13).hexdigest())]
        for typed, length in [('diir /b cmmd.exe', 16), ('dir /b cmd.exe', 0),
                              ('diir /b cmnd.exe', 0), ('dir /b cmd.exeZ', 0),
                              ('diiiiiir /b cmd.exe', 0), ('dir  /b cmd.exe', 15)]:
            with self.subTest(typed=typed):
                frame = bytearray(h.HEADER)+bytearray(h.BG*800*600)
                row = glyphs('p'*20+typed)
                for i in range(13):
                    pos = len(h.HEADER)+3*((h.TOP+i)*800+h.LEFT)
                    frame[pos:pos+len(row)] = row
                self.assertEqual(repeated_keys(frame, target), length)
                frame[pos+2*2400+1600] = 0
                self.assertEqual(repeated_keys(frame, target), 0)

    def test_backspace_recovery(self):
        from unittest.mock import Mock, patch
        from winpe_usb import Commands, Keyboard, usage
        reader = Mock()
        reader.poll.side_effect = ['cd', None]
        session = Commands(reader)
        hc = Keyboard(None, 0, 0, lambda level: None)
        hc.device.descriptors = {1, 2, 34}
        hc.device.config = 1
        hc.ep[3] = None

        def drain():
            hc.device.current = hc.device.pending.popleft()
            hc.device.delivered.append(hc.device.current[2])

        hc.poll = drain
        with patch('winpe_usb.surface', return_value=b''), patch.object(
                session.screen, 'matches', side_effect=[True]+[False]*6+[True]*3), patch(
                'winpe_usb.repeated_keys', return_value=3) as repeat:
            for now in range(45):
                if session.step(now, hc, None):
                    break
            repeat.assert_called_once()
            self.assertTrue(session.verified)
            self.assertEqual(hc.device.delivered,
                             [n for c in 'cd\b\b\bcd\n' for n in (usage(c), 0)])

    def test_bad_echo_stops_before_enter(self):
        from unittest.mock import patch
        from winpe_usb import Commands, Keyboard
        hc = Keyboard(None, 0, 0, lambda level: None)
        hc.device.descriptors = {1, 2, 34}
        hc.device.config = 1
        hc.ep[3] = None
        session = Commands()
        session.phase = 'saisie'
        session.lines.append((23, session.choices['ver'][0]))
        with patch('winpe_usb.surface', return_value=b''):
            for now in (0, 6, 44):
                self.assertFalse(session.step(now, hc, None))
            with self.assertRaisesRegex(ValueError, 'écran non confirmé'):
                session.step(45, hc, None)
        self.assertEqual(hc.device.delivered, [])
        self.assertFalse(hc.device.pending)

    def test_live_input(self):
        import os
        from winpe_usb import Input
        r, w = os.pipe()
        try:
            reader = Input(r)
            choices = {'ver', 'cd'}
            self.assertEqual(reader.poll(0, choices), '')
            os.write(w, b've')
            self.assertEqual(reader.poll(0, choices), '')
            os.write(w, b'r\r\ncd&ver\ncd\n:corriger\n:quit\n')
            self.assertEqual(reader.poll(0, choices), 'ver')
            self.assertEqual(reader.poll(1, choices), '')
            self.assertEqual(reader.poll(1, choices), 'cd')
            self.assertEqual(reader.poll(2, choices), ':corriger')
            self.assertIsNone(reader.poll(3, choices))
            self.assertIsNone(reader.poll(6, choices))
        finally:
            os.close(w)
            os.close(r)

    def test_incomplete_input(self):
        import os
        from winpe_usb import Input
        r, w = os.pipe()
        try:
            os.write(w, b'cd')
            os.close(w)
            with self.assertRaisesRegex(ValueError, 'incomplète'):
                Input(r).poll(0, {'cd'})
        finally:
            os.close(r)

    def test_feedback_and_backspace(self):
        from unittest.mock import Mock, patch
        from winpe_usb import Commands, Keyboard, usage
        reader = Mock()
        reader.poll.side_effect = [':corriger', '', 'dir /b cmd.exe', None]
        session = Commands(reader)
        hc = Keyboard(None, 0, 0, lambda level: None)
        hc.device.descriptors = {1, 2, 34}
        hc.device.config = 1
        hc.ep[3] = None

        def drain():
            hc.device.current = hc.device.pending.popleft()
            hc.device.delivered.append(hc.device.current[2])

        hc.poll = drain
        with patch('winpe_usb.surface', return_value=b''), patch.object(
                session.screen, 'matches', return_value=True) as matches:
            for now in range(80):
                if session.step(now, hc, None):
                    break
            self.assertTrue(session.verified)
            self.assertEqual(session.done, 2)
            self.assertEqual(matches.call_args_list[1].args[1][2][0], 23)
            self.assertEqual([usage('\b'), usage('/'), usage('.')], [42, 56, 55])
            self.assertEqual(hc.device.delivered,
                             [n for c in 'vev\br\ndir /b cmd.exe\n' for n in (usage(c), 0)])

    def test_dual_command_activity(self):
        self.check_command_activity(2)

    def test_quad_command_activity(self):
        self.check_command_activity(4)

    def check_command_activity(self, count):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from winpe_pair import Activity
        from winpe_usb import Commands, Keyboard
        for failure in (None, 'SPI', 'rapport', *(f'CPU {i}' for i in range(count))):
            with self.subTest(failure=failure):
                reader = Mock()
                reader.poll.side_effect = ['', ':corriger', 'cd', None]
                session = Commands(reader)
                hc = Keyboard(None, 0, 0, lambda level: None)
                hc.device.descriptors = {1, 2, 34}
                hc.device.config = 1
                hc.ep[3] = None
                stages = [SimpleNamespace(eoir={18: 0, 857: 0}) for _ in range(count)]
                activity = Activity(0, stages)

                def drain():
                    hc.device.current = hc.device.pending.popleft()
                    hc.device.delivered.append(hc.device.current[2])
                    if failure != 'SPI':
                        stages[0].eoir[857] += 1
                    if failure == 'rapport':
                        hc.device.delivered[-1] = 9

                def run():
                    for now in range(80):
                        for i, stage in enumerate(stages):
                            if now <= 1 or failure != f'CPU {i}':
                                stage.eoir[18] += 1
                        if activity.usb_step(now, session, hc, None):
                            return True
                    return False

                hc.poll = drain
                with patch('winpe_usb.surface', return_value=b''), patch.object(
                        session.screen, 'matches', return_value=True):
                    if failure:
                        with self.assertRaisesRegex(ValueError, failure if failure.startswith('CPU')
                                                    else 'transfert USB'):
                            run()
                    else:
                        self.assertTrue(run())
                        self.assertEqual(activity.replies, 2)
                        self.assertEqual(len(hc.device.delivered), 18)

    def test_require_visible_input_before_enter(self):
        from unittest.mock import patch
        from winpe_usb import Commands, Keyboard
        hc = Keyboard(None, 0, 0, lambda level: None)
        hc.device.descriptors = {1, 2, 34}
        hc.device.config = 1
        hc.ep[3] = None
        session = Commands()

        def drain():
            if hc.device.pending:
                hc.device.delivered.append(hc.device.pending.popleft()[2])

        hc.poll = drain
        with patch('winpe_usb.surface', return_value=b''), patch.object(
                session.screen, 'matches', side_effect=[False, True, False, True]):
            for now in range(9):
                self.assertFalse(session.step(now, hc, None))
            self.assertEqual(hc.device.delivered, [25, 0, 8, 0, 21, 0])
            self.assertFalse(session.step(9, hc, None))
            self.assertFalse(session.step(10, hc, None))
            self.assertFalse(session.step(11, hc, None))
            self.assertEqual(hc.device.delivered[-2:], [40, 0])
            self.assertFalse(session.verified)


class TerminalChannel(unittest.TestCase):
    def test_only_tagged_user_reads(self):
        requests = []

        class Reader:
            def exchange(self, request):
                requests.append(request)
                return ord('v')

        vm = uni.Uc(uni.UC_ARCH_ARM64, uni.UC_MODE_ARM)
        address = 0x20000
        vm.mem_map(address, 4096)
        # MRS X0, TPIDRRO_EL0 puis MRS X1, TPIDRRO_EL0.
        vm.mem_write(address, struct.pack('<II', 0xd53bd060, 0xd53bd061))
        vm.cpr_write(3, 3, 13, 0, 3, 1234)
        hook = attach(vm, Reader(), uni, arm)
        for mode, value, expected in [(0x3c5, TAG, 1234), (0x3c0, 0, 1234),
                                      (0x3c0, TAG | 3, REPLY | ord('v'))]:
            vm.reg_write(PS, mode)
            vm.reg_write(X0, value)
            vm.reg_write(X0+1, TAG)
            vm.emu_start(address, address+8, count=2)
            self.assertEqual(vm.reg_read(X0), expected)
            self.assertEqual(vm.reg_read(X0+1), 1234)
        self.assertEqual(requests, [3])
        self.assertEqual(vm.cpr_read(3, 3, 13, 0, 3), 1234)
        vm.hook_del(hook)


class Topology(unittest.TestCase):
    def table(self):
        from mu_volume import checksum
        data = bytearray(1064)
        data[:4] = b'APIC'
        for i in range(12):
            struct.pack_into('<BB2xIII', data, 44+i*80, 11, 80, i, i, 1)
        return checksum(data)

    def test_single(self):
        original = self.table()
        single = single_cpu(original)
        self.assertEqual(sum(single) % 256, 0)
        self.assertEqual(single[56:1004:80], bytes([1]+[0]*11))
        self.assertEqual(original[56:1004:80], bytes([1]*12))
        self.assertEqual(single[1004:], original[1004:])
        with self.assertRaises(ValueError):
            single_cpu(single)
        with self.assertRaises(ValueError):
            single_cpu(original[:-1])

    def test_dual(self):
        original = self.table()
        dual = enabled_cpus(original, 2)
        self.assertEqual(sum(dual) % 256, 0)
        self.assertEqual(dual[56:1004:80], bytes([1, 1]+[0]*10))
        self.assertEqual(dual[1004:], original[1004:])
        self.assertEqual(original[56:1004:80], bytes([1]*12))
        for count in (0, 3, 12):
            with self.subTest(count=count), self.assertRaises(ValueError):
                enabled_cpus(original, count)
        with self.assertRaises(ValueError):
            enabled_cpus(dual, 2)

    def test_quad(self):
        original = self.table()
        quad = enabled_cpus(original, 4)
        self.assertEqual(sum(quad) % 256, 0)
        self.assertEqual(quad[56:1004:80], bytes([1]*4+[0]*8))
        self.assertEqual(quad[1004:], original[1004:])
        self.assertEqual(original, self.table())
        with self.assertRaises(ValueError):
            enabled_cpus(quad, 4)

    def test_octa(self):
        original = self.table()
        octa = enabled_cpus(original, 8)
        self.assertEqual(sum(octa) % 256, 0)
        self.assertEqual(octa[56:1004:80], bytes([1]*8+[0]*4))
        self.assertEqual(octa[1004:], original[1004:])
        self.assertEqual(original, self.table())
        with self.assertRaises(ValueError):
            enabled_cpus(octa, 8)

    def test_round_budget(self):
        from winpe_pair import quantum_us
        self.assertEqual([quantum_us(i) for i in range(1, 5)], [2200]*4)
        self.assertEqual(quantum_us(8), 1100)
        for count in range(5, 9):
            self.assertLessEqual(count*quantum_us(count), 8800)
        for count in (0, 9):
            with self.assertRaises(ValueError):
                quantum_us(count)

    def test_ipi_routes(self):
        from winpe_pair import ipi_route
        affinities = [0, 1, 2, 3, 0x10100, 0x10101, 0x10102, 0x10103]
        self.assertEqual([ipi_route(i, a) for i, a in enumerate(affinities)],
                         [0, 1, 2, 3, 0x10000, 0x10001, 0x10002, 0x10003])
        for index, affinity in [(4, 4), (0, 0x10100), (7, 0x10102), (4, 0x100), (8, 0x10100)]:
            with self.subTest(index=index, affinity=affinity), self.assertRaises(ValueError):
                ipi_route(index, affinity)

    def test_late_admission(self):
        from types import SimpleNamespace
        from winpe_pair import Activity
        boot, third, second = [SimpleNamespace(eoir={18: 0}) for _ in range(3)]
        activity = Activity(0, [boot])
        activity.admit(12, third, 3)
        boot.eoir[18] += 1
        activity.sample(40)
        activity.admit(50, second, 2)
        with self.assertRaisesRegex(ValueError, 'déjà suivi'):
            activity.admit(51, second, 1)
        second.eoir[18] += 1
        activity.sample(53)
        self.assertEqual(activity.advances, [1, 0, 1])
        with self.assertRaisesRegex(ValueError, 'CPU 3'):
            activity.sample(57)

    def test_ipi_reasserted(self):
        from winpe_pair import PendingIPI
        watch = PendingIPI()
        watch.observe(0, 10, 0)
        watch.observe(1, 12, 0)
        self.assertEqual(watch.confirmed, 0)
        watch.observe(2, 12, 1)
        watch.observe(3, 12, 1)
        watch.observe(4, 13, 1)
        self.assertEqual(watch.confirmed, 1)
        self.assertEqual(watch.waiting, (4, 13))
        watch.observe(5, 15, 0)
        self.assertEqual(watch.confirmed, 2)
        self.assertEqual(watch.longest, 2)
        self.assertIsNone(watch.waiting)

    def test_ipi_unconfirmed(self):
        from winpe_pair import PendingIPI
        for now, ack, pending, reason in [(3, 6, 0, 'sans acquittement'),
                                          (4, 5, 1, 'recul'),
                                          (46, 6, 1, '45 s'),
                                          (46, 7, 0, '45 s')]:
            with self.subTest(reason=reason, ack=ack):
                watch = PendingIPI()
                watch.observe(1, 6, 1)
                watch.observe(2, 6, 1)
                with self.assertRaisesRegex(ValueError, reason):
                    watch.observe(now, ack, pending)

    def test_timer_activity(self):
        from types import SimpleNamespace
        from winpe_pair import Activity
        stages = [SimpleNamespace(eoir={18: 50}), SimpleNamespace(eoir={18: 0})]
        activity = Activity(0, stages)
        stages[0].eoir[18] += 1
        stages[1].eoir[18] += 1
        activity.sample(1)
        self.assertEqual(activity.advances, [1, 1])
        for now in (16, 31):
            stages[0].eoir[18] += 1
            activity.sample(now)
        with self.assertRaisesRegex(ValueError, 'CPU 1'):
            activity.sample(46)

    def test_secondary_address(self):
        from mu_stage2 import LOW_END
        from winpe_smp import entry_address
        self.assertEqual(entry_address(LOW), BACKING)
        self.assertEqual(entry_address(LOW_END-4), BACKING+LOW_END-LOW-4)
        self.assertEqual(entry_address(RAM), RAM)
        self.assertEqual(entry_address(END-4), END-4)
        for ipa in (0, LOW-4, LOW+1, LOW_END-2, LOW_END, RAM-4, END-2, END):
            with self.subTest(ipa=ipa), self.assertRaises(ValueError):
                entry_address(ipa)


class Interrupt(unittest.TestCase):
    def test_only_timer(self):
        expected = Kernel.guest_hcr
        pending = expected | VI
        timer = (1 << 62) | (0x80 << 48) | 17
        self.assertFalse(pending_timer(expected, expected, [0], 1, 0xf0))
        self.assertTrue(pending_timer(expected, pending, [0, timer], 7, 0xf0))
        for hcr, lrs, ctl, pmr in [
                (pending ^ 1, [timer], 7, 0xf0),
                (pending, [], 7, 0xf0),
                (pending, [timer, timer], 7, 0xf0),
                (pending, [timer+1], 7, 0xf0),
                (pending, [timer | 1 << 16], 7, 0xf0),
                (pending, [timer+(1 << 62)], 7, 0xf0),
                (pending, [timer], 5, 0xf0),
                (pending, [timer], 7, 0x80)]:
            with self.subTest(lrs=lrs, hcr=hcr, ctl=ctl, pmr=pmr), self.assertRaises(ValueError):
                pending_timer(expected, hcr, lrs, ctl, pmr)


class Profiles(unittest.TestCase):
    def test_deadlines(self):
        from test_winpe_init import nt_seconds, parse_options
        for args, count, seconds in [
                ('--dual-entry', 2, 90), ('--drivers', 1, 130), ('--dual --drivers', 2, 360),
                ('--quad --drivers', 4, 360), ('--quad --phase1', 4, 165),
                ('--octa --phase1', 8, 720), ('--octa --drivers', 8, 960),
                ('--dual --usb', 2, 2400), ('--quad --usb-interactive', 4, 4200)]:
            with self.subTest(args=args):
                options, rest = parse_options([*args.split(), 'media', 'ref'])
                self.assertEqual(rest, ['ref'])
                self.assertEqual(options.engines, count)
                self.assertEqual(nt_seconds(options), seconds)

    def test_incompatible(self):
        import contextlib
        import io
        from test_winpe_init import parse_options
        for args in ('--octa --usb', '--octa --continue', '--octa --phase1 --all-cpus',
                     '--dual-entry --quad', '--dual --quad --drivers', '--quad --all-cpus --drivers'):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    parse_options([*args.split(), 'media'])
                self.assertEqual(exc.exception.code, 2)


class Service(unittest.TestCase):
    def test_sac_status(self):
        self.assertEqual(sac_status('SacDrv', 0xc000025e), 'STATUS_PLUGPLAY_NO_DEVICE')
        self.assertEqual(sac_status('sacdrv', 0), 'STATUS_SUCCESS')
        self.assertEqual(sac_status('sacdrv', 0xc0000001), 'NTSTATUS 0xc0000001')
        for other in (None, '', 'disk', 'sacdrv.sys'):
            self.assertIsNone(sac_status(other, 0xc000025e))

    def test_spcr_from_live_xsdt(self):
        from types import SimpleNamespace
        from test_winpe_init import Kernel
        data = bytearray(256)
        struct.pack_into('<Q', data, 24, 64)
        struct.pack_into('<I', data, 68, 52)
        struct.pack_into('<QQ', data, 100, 160, 192)
        data[160:164] = b'APIC'
        vm = SimpleNamespace(mem_read=lambda a, n: data[a:a+n])
        stage = SimpleNamespace(vm=vm, all_described=True)
        for signature in (b'SPCR', b'GTDT'):
            data[192:196] = signature
            expected = {b'APIC': b'fixture'}
            self.assertIs(Kernel.configure_acpi(stage, 0, expected), expected)
            self.assertEqual(stage.spcr, signature == b'SPCR')

    def test_only_service(self):
        from unittest.mock import Mock, patch
        vm = Mock()
        origin = 0xfffff80200000ff8
        data = bytearray(1024)
        vm.mem_read.side_effect = lambda a, n: data[a-origin:a-origin+n]
        with patch('test_mu_efi.kernel_ipa', side_effect=lambda _, a: a):
            for name, result in [(r'\Registry\Machine\System\Services\test_1', 'test_1'),
                                 ('', None), ('a'*81, None), ('abc\nxyz', None)]:
                raw = name.encode('utf-16-le')
                struct.pack_into('<HH4xQ', data, 0, len(raw), len(raw), origin+20)
                data[20:20+len(raw)] = raw
                self.assertEqual(service_name(vm, origin), result)
            struct.pack_into('<HH4xQ', data, 0, 5, 6, origin+20)
            self.assertIsNone(service_name(vm, origin))
            self.assertIsNone(service_name(vm, 0))
            data[:15] = b'smss.exe'.ljust(15, bytes(1))
            self.assertEqual(process_image(vm, origin-0x328), 'smss.exe')
            data[1] = 10
            self.assertIsNone(process_image(vm, origin-0x328))
            self.assertIsNone(process_image(vm, 0))


class Fault(unittest.TestCase):
    def test_stage_two(self):
        ipa = REDIST+0x10412
        hpfar = ipa >> 12 << 4
        alias = 0xfffff78000a00412
        self.assertEqual(fault_ipa(0x93090047, alias, hpfar), ipa)
        # Rejeter EL1, ISV absent, permission, FnV, S1PTW et maintenance de cache.
        for esr in (0x97090047, 0x92090047, 0x9309004f, 0x93090447, 0x930900c7, 0x93090147):
            with self.subTest(esr=hex(esr)), self.assertRaises(ValueError):
                fault_ipa(esr, alias, hpfar)


class Registers(unittest.TestCase):
    def setUp(self):
        vm = self.vm = platform_vm(bytes(4096), True, model=Kernel.cpu_model)
        relocate(vm, load_host(REF, Kernel.profile), Kernel.profile)
        self.stage = Kernel(vm)
        self.stage.build()

    def access(self, ipa, size=4, value=None, *, valid=True, redist=False):
        vm = self.vm
        esr = 0x93090007 | ({1: 0, 2: 1, 4: 2, 8: 3}[size] << 22)
        if size == 8:
            esr |= 1 << 15
        if value is not None:
            esr |= 64
        vm.cpr_write(*HPFAR_EL2, ipa >> 12 << 4)
        buf = bytearray(512)
        struct.pack_into('<Q', buf, 9*8, value if value is not None else 0xabcdef)
        struct.pack_into('<QQ', buf, 34*8, esr, 0xfffff78000200000 | (ipa & 4095))
        vm.mem_write(RESULT, bytes(buf))
        # ob_gicr_access et ob_winpe_probe du binaire épinglé.
        ok = call(vm, 0x7b168 if redist else 0x7ae10, RESULT, RESULT+512)
        self.assertEqual(ok, int(valid), hex(ipa))
        result = int.from_bytes(vm.mem_read(RESULT+9*8, 8), 'little')
        if not valid or value is not None:
            self.assertEqual(result, value if value is not None else 0xabcdef)
        return result

    def test_fiq_routes(self):
        # Exécuter les séquences MRS / AND ou ORR / MSR de hv_update_fiq.
        vm, stage = self.vm, self.stage
        stage.init_hooks = []
        stage.shadow = {'fiq': 0x43}
        for offset in stage.fiq_regs:
            op = int.from_bytes(vm.mem_read(HOST+offset, 4), 'little')
            self.assertIn(op, (0xd53df168, 0xd51df168))
            stage.listen(offset, stage.apple, op)
        for offset, expected in [(0x211f4, 0x42), (0x21328, 0x43), (0x20ee8, 0x41),
                                 (0x21010, 0x43), (0x211f4, 0x42), (0x21350, 0x43),
                                 (0x20ee8, 0x41), (0x21024, 0x43)]:
            pc = HOST+offset
            vm.emu_start(pc, pc+12, count=8)
            self.assertEqual(vm.reg_read(PC), pc+12)
            self.assertEqual(stage.shadow['fiq'], expected, hex(offset))

    def test_memory_boundary(self):
        self.assertEqual(END-RAM, 1792 << 20)
        self.assertEqual(BACKING, END+LOW)
        for ipa, pa in ((END-1, END-1), (END, 0), (BACKING, 0), (LOW, BACKING)):
            self.assertEqual(call(self.vm, self.stage.translate, ipa), pa)
        self.vm.mem_write(END-1, b'A')
        self.vm.mem_write(BACKING, b'B')
        self.assertEqual(self.vm.mem_read(END-1, 1), b'A')
        self.assertEqual(self.vm.mem_read(BACKING, 1), b'B')

    def test_discovery(self):
        self.assertEqual(self.access(DIST+0xffe8), 0x30)
        self.assertEqual(self.access(REDIST+11*0x20000+0xffe8), 0x30)
        self.access(REDIST+12*0x20000+0xffe8, valid=False)
        self.assertEqual(self.access(ITS), 1 << 31)
        self.assertEqual(self.access(ITS+0x138, 8), 0)
        self.access(ITS+0x140, 8, valid=False)
        self.access(ITS+0x104, 8, valid=False)
        self.access(ITS, value=1, valid=False)
        self.access(DIST+0x7ff8, 8, 0)
        self.access(DIST+0x8000, 8, 0, valid=False)
        self.access(DIST+0x6000+89*8, 8, 1, valid=False)

    def test_ppi_enable(self):
        # Seules les deux PPI du GTDT sont disponibles sur le primaire.
        mask = (1 << 17) | (1 << 18)
        self.access(REDIST+0x10100, 4, 0xffff0000, redist=True)
        self.assertEqual(self.access(REDIST+0x10100, redist=True) >> 16, mask >> 16)
        self.access(REDIST+0x10180, 4, 1 << 17, redist=True)
        self.assertEqual(self.access(REDIST+0x10100, redist=True) >> 16, 4)

    def test_priorities(self):
        def rd(off, size=4, value=None, valid=True):
            return self.access(REDIST+off, size, value, valid=valid, redist=True)
        rd(0x10400, 4, 0x98765432)
        rd(0x10401, 1, 0xef)
        self.assertEqual(rd(0x10400), 0x9870e830)
        self.assertEqual(rd(0x10401, 1), 0xe8)
        rd(0x10412, 1, 0x27)
        self.assertEqual(rd(0x10412, 1), 0x20)
        rd(0x10402, 2, valid=False)
        rd(0x10401, 4, valid=False)
        rd(0x10420, 1, valid=False)
        rd(0x10c00, 1, valid=False)
        rd(0x10c00, 4, 0)
        rd(0x10c04, 4, 0xffffffff)
        self.assertEqual(rd(0x10c00), 0xaaaaaaaa)
        self.assertEqual(rd(0x10c04), 0)


class Vectors(unittest.TestCase):
    def setUp(self):
        vm = self.vm = platform_vm(bytes(4096), True, model=Kernel.cpu_model)
        relocate(vm, load_host(REF, Kernel.profile), Kernel.profile)
        self.stage = Kernel(vm)
        self.stage.build()
        vm.cpr_write(3, 0, 12, 0, 0, VBAR)
        # TTBR0 à 39 bits. Le premier Gio est présent, le suivant est absent.
        vm.mem_write(BACKING+8192, struct.pack('<Q', 0x401))
        vm.cpr_write(3, 0, 2, 0, 2, 25 | (1 << 23) | (2 << 32))
        vm.cpr_write(3, 0, 2, 0, 0, LOW+8192)
        vm.cpr_write(3, 0, 1, 0, 0, vm.cpr_read(3, 0, 1, 0, 0) | 1)

    def exercise(self, word, handler, esr, *, spx=True, retry=False):
        vm = self.vm
        offset = 0x200 if spx else 0
        vm.mem_write(BACKING, struct.pack('<II', word, 0xd503201f))
        vm.mem_write(BACKING+4096+offset, struct.pack(f'<{len(handler)}I', *handler))
        mode = 0x3c5 if spx else 0x3c4
        vm.reg_write(PS, mode)
        vm.cpr_write(*HCR, self.stage.guest_hcr)
        route = []

        def observe(cpu, pc, size, user):
            route.append(pc)
            if pc == LOW+4:
                cpu.emu_stop()

        vm.hook_add(uni.UC_HOOK_CODE, observe)
        vm.ctl_flush_tb()
        vm.emu_start(LOW, 0, count=16)
        vector = VBAR+offset
        path = [LOW]+[vector+4*i for i in range(len(handler))]
        self.assertEqual(route, path+([LOW] if retry else [])+[LOW+4])
        self.assertEqual(vm.cpr_read(3, 0, 5, 2, 0), esr)
        self.assertEqual(vm.reg_read(PS) & 0x3cf, mode)

    def test_peer_remap(self):
        # Même adresse virtuelle, deux sections de 1 Gio. Une autre unité
        # change le descripteur pendant que le moteur testé est à l’arrêt.
        from winpe_pair import refresh
        vm = self.vm
        data = LOW+0x3000
        vm.mem_write(BACKING, struct.pack('<II', 0xf9400020, 0xd503201f))  # LDR X0, [X1]
        vm.mem_write(BACKING+0x3000, struct.pack('<Q', 0x6040))
        vm.mem_write(0x880000000+data, struct.pack('<Q', 0x6041))
        vm.reg_write(PS, 0x3c5)
        vm.cpr_write(*HCR, self.stage.guest_hcr)
        vm.reg_write(X0+1, 0x40000000+data)
        vm.hook_add(uni.UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(), begin=LOW+4, end=LOW+4)
        vm.ctl_flush_tb()
        for target, expected in ((0, 0x6040), (0x880000000, 0x6041), (0, 0x6040)):
            vm.mem_write(BACKING+8200, struct.pack('<Q', target | 0x401))
            refresh(vm)
            vm.emu_start(LOW, 0, count=4)
            self.assertEqual(vm.reg_read(PC), LOW+4)
            self.assertEqual(vm.reg_read(X0), expected)

    def test_cycle_counter(self):
        vm = self.vm
        # Activer PMCR.E, LC et PMCNTENSET.C, semer PMCCNTR, puis le relire.
        vm.mem_write(BACKING, struct.pack('<5I', 0xd51b9c00, 0xd51b9c21, 0xd51b9d02,
                                         0xd53b9d03, 0xd53b9d04))
        start = 1 << 40
        for i, value in enumerate((0x41, 1 << 31, start)):
            vm.reg_write(X0+i, value)
        vm.reg_write(PS, 0x3c5)
        vm.cpr_write(*HCR, self.stage.guest_hcr)
        vm.hook_add(uni.UC_HOOK_CODE, lambda cpu, *args: cpu.emu_stop(),
                    begin=LOW+20, end=LOW+20)
        vm.ctl_flush_tb()
        vm.emu_start(LOW, 0, count=8)
        self.assertEqual(vm.reg_read(PC), LOW+20)
        self.assertLessEqual(start, vm.reg_read(X0+3))
        self.assertLessEqual(vm.reg_read(X0+3), vm.reg_read(X0+4))

    def test_virtual_mask(self):
        vm = self.vm
        # CNTV échu. Le gestionnaire EL2 masque sa ligne, puis l'invité
        # relit son propre CTL et réarme uniquement via CVAL.
        vm.cpr_write(3, 3, 14, 3, 1, 5)
        vm.mem_write(RESULT, struct.pack('<3I', 0xd51be320, 0xd53be320, 0xd65f03c0))
        self.assertEqual(call(vm, RESULT-HOST, 7), 7)
        # MRS X1, CNTV_CTL_EL0 / MSR CNTV_CVAL_EL0, X2 / MRS X3, CNTV_CTL_EL0.
        vm.mem_write(BACKING, struct.pack('<3I', 0xd53be321, 0xd51be342, 0xd53be323))
        vm.reg_write(X0+2, (1 << 60))
        vm.reg_write(PS, 0x3c5)
        vm.cpr_write(*HCR, self.stage.guest_hcr)
        vm.hook_add(uni.UC_HOOK_CODE, lambda cpu, *args: cpu.emu_stop(),
                    begin=LOW+12, end=LOW+12)
        vm.ctl_flush_tb()
        vm.emu_start(LOW, 0, count=8)
        self.assertEqual(vm.reg_read(PC), LOW+12)
        self.assertEqual(vm.reg_read(X0+1), 5)
        self.assertEqual(vm.reg_read(X0+3), 1)
        self.assertEqual(vm.cpr_read(3, 3, 14, 3, 2), 1 << 60)

    def test_timer_banks(self):
        vm = self.vm
        for k in (2, 3):
            vm.cpr_write(3, 3, 14, k, 2, 100+k)
            vm.cpr_write(3, 3, 14, k, 1, 3)
        vm.cpr_write(3, 3, 14, 2, 1, 0)
        self.assertEqual(vm.cpr_read(3, 3, 14, 3, 1) & 3, 3)
        self.assertEqual(vm.cpr_read(3, 3, 14, 3, 2), 103)
        self.assertEqual(vm.cpr_read(3, 3, 14, 2, 2), 102)

    def test_stop_running_guest(self):
        vm = self.vm
        # NOP puis B . sans rappel Python dans la boucle.
        vm.mem_write(BACKING, struct.pack('<II', 0xd503201f, 0x14000000))
        vm.reg_write(PS, 0x3c5)
        vm.cpr_write(*HCR, self.stage.guest_hcr)
        returned = False
        with tempfile.TemporaryDirectory(dir='build') as folder:
            marker = Path(folder)/'STOP'
            vm.hook_add(uni.UC_HOOK_CODE, lambda *_: marker.touch(), begin=LOW, end=LOW)
            vm.ctl_flush_tb()
            with self.assertRaises(SystemExit) as stopped:
                with LabStop(marker) as stop:
                    stop.vm = vm
                    run_bounded(vm, LOW, 2)
                    returned = True
            self.assertEqual(stopped.exception.code, 130)
            self.assertTrue(returned and marker.is_file())
            self.assertFalse(stop.worker.is_alive())
            self.assertEqual(vm.reg_read(PC), LOW+4)

    def test_primary_eret_after_secondary_stop(self):
        from test_winpe_init import ELR_EL2
        vm, stage = self.vm, self.stage
        site = HOST+0x78a0
        stage.interrupted = lambda: False
        vm.reg_write(PS, 0x3c9)
        vm.reg_write(PC, site)
        vm.cpr_write(*ELR_EL2, LOW+4)
        vm.hook_add(uni.UC_HOOK_CODE, stage.returning, begin=site, end=site)
        vm.ctl_flush_tb()
        stage.idle = LOW
        stage.finish_primary_trap()
        self.assertEqual((vm.reg_read(PC), stage.idle, stage.wakes), (site, None, 1))
        stage.pending = (LOW, DIST)
        stage.finish_primary_trap()
        self.assertEqual((vm.reg_read(PC), stage.pending, stage.resumed), (site, None, 1))
        self.assertFalse(stage.stop_at_return)

    def test_primary_yield_before_eret(self):
        from unittest.mock import patch
        from test_winpe_init import ELR_EL2
        vm, stage = self.vm, self.stage
        stage.interrupted = lambda: False
        stage.idle = LOW
        vm.reg_write(PS, 0x3c9)
        vm.reg_write(PC, RESULT)
        vm.mem_write(RESULT, struct.pack('<I', 0xd503207f))
        vm.cpr_write(*ELR_EL2, LOW+4)
        site = HOST+0x78a0
        vm.hook_add(uni.UC_HOOK_CODE, stage.returning, begin=site, end=site)
        vm.ctl_flush_tb()
        attempts = []

        def yield_once(cpu, pc, remaining):
            attempts.append(pc)
            if len(attempts) == 2:
                cpu.emu_start(site, 0, count=1)

        with patch('test_winpe_init.run_bounded', side_effect=yield_once):
            stage.finish_primary_trap()
        self.assertEqual(attempts, [RESULT, RESULT])
        self.assertEqual(stage.wakes, 1)
        self.assertFalse(stage.stop_at_return)

    def test_primary_bad_return(self):
        from test_winpe_init import ELR_EL2
        vm, stage = self.vm, self.stage
        stage.idle = LOW
        vm.reg_write(PS, 0x3c5)
        with self.assertRaisesRegex(ValueError, 'hors EL2'):
            stage.finish_primary_trap()
        vm.reg_write(PS, 0x3c9)
        vm.cpr_write(*ELR_EL2, LOW)
        with self.assertRaisesRegex(ValueError, 'reprise WFI incorrecte'):
            stage.returning(vm, HOST+0x78a0, 4, None)
        self.assertEqual(stage.wakes, 0)

    def test_idle_wake(self):
        self.check_wake(200)

    def test_idle_half_second(self):
        self.check_wake(2)

    def test_idle_yields_to_peer(self):
        self.check_wake(1, paired=True)

    def check_wake(self, divisor, paired=False):
        # EL1 WFI piégé par TWI. Le vecteur EL2 attend à son tour la FIQ.
        from test_hv_timer import TICKS
        vm = self.vm
        vector = RESULT+0x400
        wait = struct.pack('<II', 0xd503207f, 0xd503201f)
        vm.mem_write(BACKING, wait)
        vm.mem_write(vector, wait)
        vm.cpr_write(3, 4, 12, 0, 0, RESULT)
        vm.reg_write(PS, 0x3c5)
        vm.cpr_write(*HCR, self.stage.guest_hcr)
        route = []

        def observe(cpu, pc, size, user):
            route.append(pc)
            if pc == vector and len(route) == 2:
                self.assertEqual(cpu.cpr_read(3, 4, 5, 2, 0), 0x07e00000)
                self.assertEqual(cpu.cpr_read(3, 4, 4, 0, 1), LOW)
                hz = cpu.cpr_read(3, 3, 14, 0, 0)
                now = cpu.cpr_read(3, 3, 14, 0, 2)
                cpu.cpr_write(3, 3, 14, 3, 2, now+hz//divisor)
                cpu.cpr_write(3, 3, 14, 3, 1, 1)
                TICKS(cpu._uch, 1)
            elif pc == vector+4:
                cpu.emu_stop()

        vm.hook_add(uni.UC_HOOK_CODE, observe)
        vm.ctl_flush_tb()
        if paired:
            from test_window_ipi import LINK
            peer = platform_vm(bytes(4096), True, model=Kernel.cpu_model)
            self.assertTrue(LINK(peer._uch, 1, 1, vm._uch))
        vm.emu_start(LOW, 0, count=8)
        if paired:
            self.assertEqual(route, [LOW, vector])
            self.assertEqual(vm.reg_read(PC), vector)
            self.assertEqual(vm.cpr_read(3, 3, 14, 3, 1), 1)
            vm.cpr_write(3, 3, 14, 3, 2, 1)
            vm.emu_start(vector, 0, count=8)
            self.assertEqual(route, [LOW, vector, vector, vector+4])
        else:
            self.assertEqual(route, [LOW, vector, vector+4])
        self.assertEqual(vm.cpr_read(3, 3, 14, 3, 1), 5)

    def test_user_call(self):
        vm = self.vm
        vm.mem_write(BACKING+8192, struct.pack('<Q', 0x4c1))  # TTBR0, lecture seule EL0 et EL1
        vm.mem_write(BACKING, struct.pack('<I', 0xd4000001))
        vm.mem_write(BACKING+4096+0x400, struct.pack('<I', ERET))
        vm.reg_write(PS, 0x3c0)
        vm.cpr_write(*HCR, self.stage.guest_hcr)
        route = []

        def observe(cpu, pc, size, user):
            route.append(pc)
            if pc == LOW+4:
                cpu.emu_stop()

        vm.hook_add(uni.UC_HOOK_CODE, observe)
        vm.ctl_flush_tb()
        vm.emu_start(LOW, 0, count=6)
        self.assertEqual(route, [LOW, VBAR+0x400, LOW+4])
        self.assertEqual(vm.reg_read(PC), LOW+4)
        self.assertEqual(vm.cpr_read(3, 0, 5, 2, 0), 0x56000000)
        self.assertEqual(vm.cpr_read(3, 0, 4, 0, 0) & 31, 0)
        self.assertEqual(vm.reg_read(PS) & 31, 0)

    def test_svc(self):
        self.exercise(0xd4000021, (ERET,), 0x56000001)

    def test_brk_sp0(self):
        self.exercise(0xd4200040, NEXT, 0xf2000002, spx=False)

    def test_undefined(self):
        self.exercise(0, NEXT, 0x02000000)

    def test_translation_retry(self):
        vm = self.vm
        addr = 0x40103000
        vm.mem_write(BACKING+0x3000, b'OpenBoot')
        vm.reg_write(X0, addr)
        vm.reg_write(X0+2, 0x401)
        vm.reg_write(X0+3, LOW+8200)
        # LDR X5,[X0] en faute. Le vecteur installe le bloc avec STR X2,[X3],
        # DSB SY et ISB. ERET réexécute le LDR à la même adresse.
        self.exercise(0xf9400005, (0xf9000062, 0xd5033f9f, 0xd5033fdf, ERET),
                      0x96000005, retry=True)
        self.assertEqual(vm.cpr_read(3, 0, 6, 0, 0), addr)
        self.assertEqual(vm.reg_read(X0+5).to_bytes(8, 'little'), b'OpenBoot')


if __name__ == '__main__':
    signal.alarm(12)
    unittest.main()
