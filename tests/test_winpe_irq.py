"""Interrompre le relevé Mu avec une vraie PPI 17 en attente, sans démarrer NT."""
from pathlib import Path
import signal
import sys
import threading

from test_winpe_init import Kernel, VI, e, watch_memory
from mu_boot import require, uni
from mu_console import PC
from mu_handoff import HOST
from test_psci_timer import run_bounded


class Pending(Kernel):
    def verify_guest(self):
        vm = self.vm
        if not self.timer_pending():
            # Arrêter le moteur à la prochaine sortie de m1n1 portant VI.
            def observe(cpu, pc, size, user):
                if cpu.cpr_read(*e.timer.HCR) & VI:
                    cpu.emu_stop()

            hook = vm.hook_add(uni.UC_HOOK_CODE, observe, begin=HOST+0x78a0, end=HOST+0x78a0)
            try:
                vm.ctl_flush_tb()
                run_bounded(vm, vm.reg_read(PC), 2)
            finally:
                vm.hook_del(hook)
                vm.ctl_flush_tb()
        require(self.timer_pending(), 'aucune PPI naturelle à la fin du relevé')
        print('HCR_EL2 avant acquittement', hex(vm.cpr_read(*e.timer.HCR)), flush=True)
        super().verify_guest()
        print('HCR_EL2 après acquittement', hex(vm.cpr_read(*e.timer.HCR)), flush=True)


if __name__ == '__main__':
    signal.alarm(165)
    threading.Thread(target=watch_memory, daemon=True).start()
    e.run(Path(sys.argv.pop(1)), loader=Pending)
    signal.alarm(0)
