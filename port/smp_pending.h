/* Horloge physique commune à EL2. Une seule réservation par emplacement. */
/* Même segment exécutable, avant la frontière de 16 Kio du texte principal. */
#define OB_TIME __attribute__((noinline, section(".init.ob_pending")))
enum { OB_WAIT_ENTRY = 9, OB_EXPIRED };
static u64 ob_since[MAX_CPUS] __attribute__((section(".ob_smp_bss")));

OB_TIME static u64 ob_now(void)
{
    sysop("isb");
    return mrs(CNTPCT_EL0);
}

OB_TIME static void ob_arm_entry(int cpu)
{
    /* L'entrée peut déjà avoir gagné avant le retour de ob_send. */
    ob_since[cpu] = ob_now();
    ob_move(&ob_gates[cpu], OB_OFFER, OB_WAIT_ENTRY);
}

OB_TIME static bool ob_expire(int cpu)
{
    unsigned *gate = &ob_gates[cpu];
    if (__atomic_load_n(gate, __ATOMIC_ACQUIRE) != OB_WAIT_ENTRY)
        return false;
    /* Une seconde en laboratoire. La soustraction non signée tolère le bouclage. */
    u64 hz = mrs(CNTFRQ_EL0);
    if (hz && ob_now() - ob_since[cpu] < hz)
        return false;
    if (ob_move(gate, OB_WAIT_ENTRY, OB_EXPIRED)) {
        ob_psci_offline(cpu);
        return true;
    }
    return false;
}

OB_TIME static void ob_pending_sweep(void)
{
#pragma clang loop unroll(disable)
    for (int cpu = 0; cpu < MAX_CPUS; ++cpu)
        ob_expire(cpu);
}

OB_TIME static bool ob_claim(int cpu)
{
    if (ob_admit(&ob_gates[cpu]))
        return true;
    return !ob_expire(cpu) && ob_move(&ob_gates[cpu], OB_WAIT_ENTRY, OB_ADMITTED);
}

OB_TIME static void ob_pending_tick(void)
{
    hv_wdt_pet();
    if (chip_id == T6040)
        ob_pending_sweep();
}

OB_TIME bool ob_pending_smc(struct exc_info *ctx)
{
    extern bool hv_handle_psci_smc(struct exc_info *ctx);
    if (chip_id == T6040)
        ob_pending_sweep();
    return hv_handle_psci_smc(ctx);
}
