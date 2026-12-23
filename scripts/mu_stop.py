"""Profil m1n1 compilé avec reprise et arrêt autonome du seul vCPU de laboratoire."""
import struct

from mu_layout import site, text_size
from mu_boot import require, uni
from mu_handoff import HOST, Profile, QUARANTINE, main
from mu_sync import Host, PMCR, READ_BIT, Sync, u64

ACTIVE, OBSERVED = HOST+QUARANTINE, HOST+site(0x109f48)
ARMED, STATUS = HOST+site(0x11fd98), HOST+site(0x11fd90)
RETRY = HOST+site(0x77694)
STOP_REGS = {site(0x77660): PMCR, site(0x7767c): PMCR ^ READ_BIT}
TEXT_SIZE = text_size()


class Linked(Sync):
    trace_prefix = 'linked.'
    profile = Profile('audit/t6040-stop.sha256', 0x8bad0, 0x91020, site(0x5a5b8), site(0x43dec),
                      site(0x63fe4), site(0x6b290), site(0x6004c), site(0x46b18))
    handler = HOST+site(0x775c0)
    seed_guest = True
    expected_parked = 0

    def __init__(self, vm):
        # La relocalisation initiale inclut des pointeurs dans les vecteurs.
        self.text = bytes(vm.mem_read(HOST, TEXT_SIZE))
        vm.mem_protect(HOST, TEXT_SIZE, uni.UC_PROT_READ | uni.UC_PROT_EXEC)
        super().__init__(vm)

    def progress(self):
        return u64(self.vm, STATUS)

    def install_handler(self, *, arm=True, retry=False):
        self.host = Host(self.vm, target=self.handler, extra_regs=STOP_REGS,
                         seed_guest=self.seed_guest, profile=self.profile)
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
        require(self.vm.mem_read(ACTIVE, 4) == bytes(4) and
                u64(self.vm, OBSERVED) == self.expected_parked,
                'quarantaine inattendue')
        print('Reprise compilée dans m1n1, code intact après relocalisation')


if __name__ == '__main__':
    main(stage2=Linked)
