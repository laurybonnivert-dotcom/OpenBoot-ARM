"""Refuser la première publication ADT et poursuivre le démarrage de Mu en EL1."""
from mu_boot import ADT, ARGS, arm, require
from mu_handoff import HOST, main
from mu_remap import TLBI
from mu_retry import SYNC, WINDOW
from mu_stage2 import ADT_PAGE
from mu_stop import Linked
from mu_sync import check_lock


class Recover(Linked):
    trace_prefix = 'recover.'

    def install_handler(self):
        super().install_handler(retry=True)
        self.attempts = 0

    def route(self):
        steps = super().route()
        index = steps.index((HOST+WINDOW, 1, (ADT, ADT_PAGE)))+1
        # Le premier appel ADT sera refusé avant écriture. Le verrou reste
        # détenu pendant la restauration puis l'unique nouvelle tentative.
        rollback = [(HOST+WINDOW, 8, (ARGS, 0)), (HOST+SYNC, 8, (1,)), (TLBI, 8, ()),
                    (HOST+WINDOW, 8, (ARGS, ARGS)), (HOST+SYNC, 8, (0,))]
        retry = [(pc, 1, args) for pc, args in self.operations()]
        return steps[:index]+rollback+retry+steps[index+1:]

    def observe(self, vm, pc, size, data):
        super().observe(vm, pc, size, data)
        if pc in (HOST+WINDOW, HOST+SYNC, TLBI):
            check_lock(vm, True)
        if pc == HOST+WINDOW and vm.reg_read(arm.UC_ARM64_REG_X0) == ADT:
            self.attempts += 1
            if self.attempts == 1:
                vm.reg_write(arm.UC_ARM64_REG_X1, ADT_PAGE | 1)

    def verify_guest(self):
        super().verify_guest()
        require(self.attempts == 2, 'nombre de tentatives de publication ADT')
        print('Refus ADT injecté → restauration → seconde publication sous verrou → reprise')


if __name__ == '__main__':
    main(stage2=Recover)
