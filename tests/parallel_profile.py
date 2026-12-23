"""Profil m1n1 t6040-halt, rendez-vous, quarantaine et arbitrage PSCI."""
from dataclasses import replace
from test_mu_halt import Halt


class Parallel(Halt):
    trace_prefix = 'mu-psci-parallel.'
    profile = replace(Halt.profile, manifest='audit/t6040-parallel.sha256',
                      begin=0x8fb18, end=0x95080)


class Inflight(Parallel):
    trace_prefix = 'mu-psci-inflight.'
    profile = replace(Parallel.profile, manifest='audit/t6040-inflight.sha256',
                      begin=0x8fb38, end=0x950a0)
