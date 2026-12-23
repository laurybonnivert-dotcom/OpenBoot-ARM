/* Extension privée du banc J614s. Une demande ne vaut jamais confirmation. */
#include "topology.h"
#define OB_HALT __attribute__((noinline, section(".init.ob_halt")))
#define OB_STOP_SMC 0xc200ff01u
enum { OB_STOP_REQUESTED = 13, OB_PARKING, OB_HALTED };

OB_HALT static void ob_stop_ipi(int cpu)
{
    sysop("dsb sy");
    smp_send_ipi(cpu);
    sysop("sev");
}

OB_HALT static int ob_request_stop(u64 target)
{
    if (smp_id() != boot_cpu_idx)
        return PSCI_STATUS_OPERATION_DENIED;
    for (unsigned i = 0; i < OB_VCPUS; ++i) {
        u64 affinity;
        if (ob_guest_affinity(i, &affinity) || (target | BIT(31)) != (affinity | BIT(31)))
            continue;
        int cpu = ob_host_cpu(i);
        if (cpu < 0 || cpu >= MAX_CPUS || cpu == boot_cpu_idx)
            return PSCI_STATUS_OPERATION_DENIED;
        if (!ob_move(&ob_gates[cpu], OB_COMMITTED, OB_STOP_REQUESTED))
            return PSCI_STATUS_OPERATION_DENIED;
        ob_stop_ipi(cpu);
        return PSCI_STATUS_SUCCESS;
    }
    return PSCI_STATUS_INVALID_PARAMETERS;
}

OB_HALT bool ob_halt_smc(struct exc_info *ctx)
{
    if (chip_id != T6040 || ctx->regs[0] != OB_STOP_SMC)
        return hv_handle_psci_smc(ctx);
    ctx->regs[0] = (ctx->regs[2] || ctx->regs[3]) ? PSCI_STATUS_INVALID_PARAMETERS :
                   ob_request_stop(ctx->regs[1]);
    return true;
}

/* Appelé hors verrou global. Seule la cible peut se retirer de l'invité. */
OB_HALT void ob_halt_here(void)
{
    if (chip_id != T6040)
        return;
    int cpu = smp_id();
    if (cpu < 0 || cpu >= MAX_CPUS || cpu == boot_cpu_idx)
        return;
    unsigned *gate = &ob_gates[cpu];
    unsigned state = __atomic_load_n(gate, __ATOMIC_ACQUIRE);
    if (state == OB_HALTED || state == OB_PARKING)
        hv_quarantine_park();
    if (state != OB_STOP_REQUESTED || !ob_move(gate, OB_STOP_REQUESTED, OB_PARKING))
        return;

    sysop("msr daifset, 15");
    __atomic_store_n(&hv_started_cpus[cpu], false, __ATOMIC_RELEASE);
    __atomic_and_fetch(&hv_cpus_in_guest, ~BIT(cpu), __ATOMIC_ACQ_REL);
    __atomic_store_n(gate, OB_HALTED, __ATOMIC_RELEASE);
    ob_psci_offline(cpu);
    hv_quarantine_park();
}
