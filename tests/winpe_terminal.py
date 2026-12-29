"""Terminal ligne par ligne pour la sonde WinPE. Aucune commande hôte."""
import os
import re
import select

TAG = 0x4f424b494f310000
REPLY = 0x4f424b494f320000
LIMIT = 16
MAX_ROWS = 20
# Noms lus dans Windows/System32 sur le WIM épinglé, sans dépendre de l’ordre FAT.
W_EXE = frozenset("""wallpaperhost.exe werfault.exe werfaultsecure.exe wermgr.exe
wevtutil.exe wimserv.exe wininit.exe winlogon.exe winpeshl.exe wowreg32.exe
wpeinit.exe wpeutil.exe wpr.exe""".split())
LISTINGS = {f'dir /b {prefix}*.exe': sorted(x for x in W_EXE if x.startswith(prefix))
            for prefix in ('win', 'wp', 'w')}
CHOICES = 'ver, cd, dir /b cmd.exe, dir /b win*.exe, dir /b wp*.exe, dir /b w*.exe, echo texte, :quit'


def allowed(cmd):
    if cmd in LISTINGS or cmd in ('ver', 'cd', 'dir /b cmd.exe'):
        return True
    return (re.fullmatch(r'echo [a-z0-9 ]{1,32}', cmd) is not None
            and cmd[5:] == cmd[5:].strip() and cmd[5:] not in ('on', 'off'))


def correct(cmd, answer):
    if cmd in LISTINGS:
        return sorted(answer.lower().split('\n')) == LISTINGS[cmd]
    if cmd == 'ver':
        return re.fullmatch(r'Microsoft Windows \[Version 10\.0\.26100(?:\.[0-9]+)?\]', answer)
    if cmd == 'cd':
        return answer.lower() == r'x:\windows\system32'
    if cmd == 'dir /b cmd.exe':
        return answer.lower() == 'cmd.exe'
    return cmd.startswith('echo ') and answer == cmd[5:]


class Terminal:
    """Ne lire le descripteur du terminal qu'à la demande de la sonde."""
    def __init__(self, fd=0):
        self.fd = fd
        self.pending = bytearray()
        self.command = None
        self.offset = 0
        self.answer = ''
        self.done = 0
        self.scrolled = 0
        self.rows = 0
        self.closed = False
        self.waiting = False

    def poll(self):
        if not self.waiting:
            print(f'WinPE [{self.done+1}/{LIMIT}] > ', end='', flush=True)
            self.waiting = True
        # Une seule ligne, même si plusieurs arrivent dans le même tuyau.
        for _ in range(128):
            if not select.select([self.fd], [], [], 0)[0]:
                return 0
            c = os.read(self.fd, 1)
            if c in (b'', b'\n'):
                self.waiting = False
                cmd = self.pending.removesuffix(b'\r').decode('ascii', 'replace')
                self.pending.clear()
                if not c or cmd == ':quit':
                    self.closed = True
                    return 255
                if not allowed(cmd):
                    print('Ligne refusée. Choisir parmi', CHOICES, flush=True)
                    return 0
                self.command = cmd
                self.offset = 0
                return ord(cmd[0])
            if len(self.pending) < 64:
                self.pending.extend(c)
        return 0

    def exchange(self, request):
        if self.closed:
            return 255
        if self.command is None:
            return self.poll() if request == 0 else 255
        if self.offset < len(self.command):
            if request != self.offset+1:
                return 255
            self.offset += 1
            return ord(self.command[self.offset]) if self.offset < len(self.command) else 0
        if request == 0x201:
            if (self.command not in LISTINGS or not self.answer or self.answer.endswith('\n')
                    or self.answer.count('\n')+1 >= len(LISTINGS[self.command])):
                return 0
            self.answer += '\n'
            return 1
        if 0x120 <= request <= 0x17e and len(self.answer.rsplit('\n', 1)[-1]) < 120:
            self.answer += chr(request & 255)
            return 1
        scroll = 0 if request == 0x200 else request-0x300
        if request != 0x200 and not 1 <= scroll <= MAX_ROWS:
            return 255
        print(f'Réponse WinPE > {self.answer}', flush=True)
        if not correct(self.command, self.answer):
            print('Réponse inattendue, arrêt de la saisie.', flush=True)
            return 0
        self.done += 1
        self.scrolled += scroll
        self.rows += 1 + self.answer.count('\n')
        self.closed = self.done == LIMIT
        self.command = None
        self.answer = ''
        return 1

    def verified(self):
        return self.closed and self.done > 0 and self.command is None


def attach(vm, terminal, uni, arm):
    """Canal émulé de la sonde. Laisser passer les autres lectures MRS."""
    x0 = arm.UC_ARM64_REG_X0

    def receive(cpu, reg, cp, user):
        if (reg != x0 or cp[:5] != (13, 0, 3, 3, 3) or cp.val & ~0xffff != TAG
                or cpu.reg_read(arm.UC_ARM64_REG_PSTATE) & 31):
            return 0
        cpu.reg_write(x0, REPLY | terminal.exchange(cp.val & 0xffff))
        return 1

    return vm.hook_add(uni.UC_HOOK_INSN, receive, None, 0x10000, 0x7fffffffffff,
                       arm.UC_ARM64_INS_MRS)
