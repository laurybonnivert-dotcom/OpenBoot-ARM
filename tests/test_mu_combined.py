"""Lancer Mu complet avec le profil t6040-halt et OB_RENDEZVOUS=1."""
from dataclasses import replace
import sys


def run(mode):
    sys.path.insert(0, 'scripts')
    from mu_layout import use_rendezvous
    inflight = mode == 'inflight'
    parallel = mode == 'parallel' or inflight
    quarantine = mode == 'quarantine' or parallel
    use_rendezvous(quarantine=quarantine, parallel=parallel, inflight=inflight)
    from test_mu_halt import Halt, Stop, Eleven, Shared, main

    class Combined(Halt):
        trace_prefix = 'mu-rendezvous.'
        profile = replace(Halt.profile, manifest='audit/t6040-rendezvous.sha256',
                          begin=0x8fae0, end=0x95030)

    stage = Combined
    if parallel:
        from parallel_profile import Inflight, Parallel
        from mu_psci_parallel import Simultaneous
        stage = Inflight if inflight else Parallel
        flag, client = '--halt', Simultaneous
    elif quarantine:
        from mu_isolate import Isolate
        from test_rv_quarantine import IMAGE
        Combined.profile = replace(Halt.profile, manifest=IMAGE.manifest,
                                   begin=IMAGE.begin, end=IMAGE.end)
        flag, client = '--halt', Isolate
    elif mode == 'normal':
        flag, client = '--active', Eleven
    elif mode == 'switch':
        from mu_switch import Switch
        flag, client = '--halt', Switch
    elif mode in ('publishing', 'silent', 'unconfirmed'):
        flag, client = '--halt', Stop
    else:
        raise SystemExit('Mode attendu parmi normal, publishing, silent, unconfirmed, switch, quarantine, parallel, inflight')
    console = main(stage2=stage, probe_args=(flag,), shared=Shared(),
                   console_factory=lambda *args: client(*args, mode))
    if quarantine:
        console.isolate()


if __name__ == '__main__':
    run(sys.argv.pop(1))
