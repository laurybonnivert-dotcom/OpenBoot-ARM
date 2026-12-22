/* Inclus dans smp.c, avec la table SMP et la signalisation de m1n1. */
#include "smp_gate.h"
#ifndef OB_POLL_LIMIT
#define OB_POLL_LIMIT 8192u
#endif

__attribute__((noinline, section(".ob_smp")))
unsigned ob_send(int cpu, void *callback, u64 arg, unsigned phase)
{
    struct spin_table *box = &spin_table[cpu];
    u64 flag = __atomic_load_n(&box->flag, __ATOMIC_ACQUIRE);
    if (!flag || __atomic_load_n(&box->target, __ATOMIC_ACQUIRE))
        return phase;
    box->args[0] = arg;
    box->args[1] = box->args[2] = box->args[3] = 0;
    sysop("dmb sy");
    __atomic_store_n(&box->target, (u64)callback, __ATOMIC_RELEASE);
    sysop("dsb sy");
    smp_send_ipi(cpu);
    sysop("sev");

    unsigned left = OB_POLL_LIMIT;
    while (__atomic_load_n(&box->flag, __ATOMIC_ACQUIRE) == flag) {
        if (!--left)
            return phase;
        sysop("dmb sy");
    }
    if (phase == OB_ENTER_ACK)
        return 0;
    left = OB_POLL_LIMIT;
    while (__atomic_load_n(&box->target, __ATOMIC_ACQUIRE)) {
        if (!--left)
            return phase + 1;
        sysop("dmb sy");
    }
    return 0;
}
