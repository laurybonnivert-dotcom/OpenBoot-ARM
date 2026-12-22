/* Inclus dans hv.c. Le primaire ne publie jamais un CPU fictif dans le masque. */
#include "smp_gate.h"
#define OB_CODE __attribute__((noinline, section(".ob_smp")))

static unsigned ob_gates[MAX_CPUS] __attribute__((section(".ob_smp_bss")));
unsigned ob_send(int cpu, void *callback, u64 arg, unsigned phase);
unsigned ob_prepare_mmu(int cpu);
void ob_psci_offline(int cpu);

OB_CODE bool ob_available(int cpu)
{
    return cpu >= 0 && cpu < MAX_CPUS && cpu != boot_cpu_idx &&
           __atomic_load_n(&ob_gates[cpu], __ATOMIC_ACQUIRE) == OB_FREE && smp_is_alive(cpu);
}

OB_CODE int ob_start_checked(int cpu, void *entry, u64 regs[4])
{
    /* L'appelant a déjà validé la topologie et réservé le domaine PSCI. */
    unsigned *gate = &ob_gates[cpu];
    if ((u64)entry >= BIT(44)) {
        ob_psci_offline(cpu);
        return PSCI_STATUS_INVALID_ADDRESS;
    }
    if (!ob_move(gate, OB_FREE, OB_PREPARE)) {
        ob_psci_offline(cpu);
        return PSCI_STATUS_OPERATION_DENIED;
    }
    struct hv_secondary_launch_context *launch = &secondary_launch[cpu];
    launch->entry = entry;
    memcpy(launch->regs, regs, sizeof(launch->regs));
    sysop("dsb ishst");

    unsigned failure = ob_prepare_mmu(cpu);
    if (!failure)
        failure = ob_send(cpu, hv_init_secondary, (u64)&hv_secondary_info, OB_INIT_ACK);
    if (!failure) {
        __atomic_store_n(gate, OB_OFFER, __ATOMIC_RELEASE);
        failure = ob_send(cpu, hv_enter_secondary, (u64)launch, OB_ENTER_ACK);
    }
    if (!failure || !ob_cancel(gate, failure))
        return PSCI_STATUS_SUCCESS;
    /* La case, la pile et le contexte restent réservés au destinataire tardif. */
    ob_psci_offline(cpu);
    return PSCI_STATUS_INTERNAL_FAILURE;
}

OB_CODE static bool ob_enter_checked(void)
{
    int cpu = smp_id();
    if (cpu < 0 || cpu >= MAX_CPUS || !ob_admit(&ob_gates[cpu]))
        return false;
    __atomic_store_n(&hv_started_cpus[cpu], true, __ATOMIC_RELEASE);
    __atomic_or_fetch(&hv_cpus_in_guest, BIT(cpu), __ATOMIC_ACQ_REL);
    if (__atomic_load_n(&hv_guest_quarantine_active, __ATOMIC_ACQUIRE) || !ob_psci_ready()) {
        __atomic_store_n(&hv_started_cpus[cpu], false, __ATOMIC_RELEASE);
        return false;
    }
    return true;
}
