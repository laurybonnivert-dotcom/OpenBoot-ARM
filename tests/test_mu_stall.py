"""Contre-épreuve du suivi des compteurs. Suspendre un seul moteur sous charge."""
import threading

from test_mu_load import Halt, Load, Shared, Stalled, Worker
from mu_boot import require
from mu_handoff import main


class FrozenWorker(Worker):
    def compute(self, client):
        # Attendre un intervalle complet où les douze compteurs avancent.
        if self.cpu == 11 and client.samples:
            client.frozen.set()
            require(client.abort.wait(8), 'blocage non détecté dans le délai du banc')
            return
        super().compute(client)


class Fault(Load):
    core_type = FrozenWorker
    frozen = threading.Event()


if __name__ == '__main__':
    try:
        main(stage2=Halt, probe_args=('--load',), shared=Shared(),
             console_factory=lambda *args: Fault(*args, 10))
    except Stalled as error:
        require(Fault.frozen.is_set() and error.stuck == [11], 'mauvais diagnostic de blocage')
        print(f'CPU 11 figé détecté à {error.elapsed:.2f} s, onze autres compteurs en progression')
    else:
        raise SystemExit('Charge déclarée réussie malgré le blocage injecté')
