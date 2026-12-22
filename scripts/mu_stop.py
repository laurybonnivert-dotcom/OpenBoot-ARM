"""Profil m1n1 compilé avec reprise et arrêt autonome du seul vCPU de laboratoire."""
import struct

from mu_boot import require, uni
from mu_handoff import HOST, QUARANTINE, main
from mu_sync import Host, PMCR, READ_BIT, Sync, u64

ACTIVE, OBSERVED = HOST+QUARANTINE, HOST+0x109f48
ARMED, STATUS = HOST+0x11fd98, HOST+0x11fd90
RETRY = HOST+0x76a80
STOP_REGS = {0x76a4c: PMCR, 0x76a68: PMCR ^ READ_BIT}
TEXT_SIZE = 0x78000


class Linked(Sync):
    trace_prefix = 'linked.'
    profile = ('audit/t6040-stop.sha256', 0x8ba78, 0x90fc8)
    handler = HOST+0x769ac
    seed_guest = True

    def __init__(self, vm):
        # La relocalisation initiale inclut des pointeurs dans les vecteurs.
        self.text = bytes(vm.mem_read(HOST, TEXT_SIZE))
        vm.mem_protect(HOST, TEXT_SIZE, uni.UC_PROT_READ | uni.UC_PROT_EXEC)
        super().__init__(vm)

    def progress(self):
        return u64(self.vm, STATUS)

    def install_handler(self, *, arm=True, retry=False):
        self.host = Host(self.vm, target=self.handler, extra_regs=STOP_REGS,
                         seed_guest=self.seed_guest)
        require(self.vm.mem_read(ARMED, 4) == bytes(4) and self.progress() == 0,
                'état initial du banc EL2')
        if arm:
            self.vm.mem_write(ARMED, struct.pack('<I', 2 if retry else 1))
        self.check_text()

    def check_text(self):
        require(self.vm.mem_read(HOST, TEXT_SIZE) == self.text, 'code m1n1 modifié')

    def route(self):
        steps = super().route()
        steps.insert(steps.index((self.handler, 0, ()))+1, (RETRY, 0, ()))
        return steps

    def verify_guest(self):
        super().verify_guest()
        self.check_text()
        require(self.vm.mem_read(ACTIVE, 4) == bytes(4) and u64(self.vm, OBSERVED) == 0,
                'quarantaine inattendue')
        print('Reprise compilée dans m1n1, code intact après relocalisation')


if __name__ == '__main__':
    main(stage2=Linked)
