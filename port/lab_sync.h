/* Essai coopératif isolé. Le seul appel privé n'accepte ni adresse,
 * ni taille, ni identifiant de CPU de l'invité. Hors du banc il est inactif. */
extern u64 hv_cpus_in_guest;
#define OB_WINDOW_IPA 0x700008000ULL
#define OB_WINDOW_PA  0x710000000ULL
static struct ob_window ob_shared;
static u64 ob_release, ob_failed, ob_budget;

OB_S2_FN bool ob_sync_arm(u64 budget)
{
    u64 participants = 0, desc;
    u8 shift;
    for (unsigned i = 0; i < OB_VCPUS; ++i)
        participants |= BIT(ob_host_cpu(i));
    if (smp_id() != boot_cpu_idx || ob_budget || !budget || budget > 100000000 ||
        __atomic_load_n(&hv_cpus_in_guest, __ATOMIC_ACQUIRE) != participants ||
        !hv_stage2_get_leaf(OB_WINDOW_IPA, &desc, &shift) || shift != 14 ||
        (desc & PTE_TARGET_MASK) != OB_WINDOW_PA)
        return false;
    __atomic_store_n(&ob_budget, budget, __ATOMIC_RELEASE);
    return true;
}

/* En cas d'échec, même les retardataires restent en EL2. Aucun ERET
 * sur une page retirée et aucune réutilisation de l'ancienne page. */
OB_S2_FN static void __attribute__((noreturn)) ob_sync_hold(void)
{
    for (;;)
        sysop("wfe");
}

OB_S2_FN static void __attribute__((noreturn)) ob_sync_abort(u64 reason)
{
    __atomic_store_n(&ob_failed, reason, __ATOMIC_RELEASE);
    ob_sync_hold();
}

OB_S2_FN static void ob_collect(u64 *acks, u64 ticket, u64 reason)
{
    u64 left = ob_budget;
    for (unsigned i = 0; i < OB_VCPUS; ++i)
        while (__atomic_load_n(&acks[i], __ATOMIC_ACQUIRE) != ticket)
            if (!--left)
                ob_sync_abort(reason);
}

OB_S2_FN bool ob_sync_smc(u64 function)
{
    if (function != 0xc6004f42 || !__atomic_load_n(&ob_budget, __ATOMIC_ACQUIRE))
        return false;
    unsigned cpu = smp_id();
    bool leader = cpu == boot_cpu_idx;
    struct ob_window *w = &ob_shared;
    u64 ticket = __atomic_load_n(&ob_release, __ATOMIC_ACQUIRE) + 1;
    if (ob_vcpu(cpu) < 0 || !ticket ||
        !(__atomic_fetch_and(&hv_cpus_in_guest, ~BIT(cpu), __ATOMIC_ACQ_REL) & BIT(cpu)))
        ob_sync_abort(3);
    if (__atomic_load_n(&ob_failed, __ATOMIC_ACQUIRE))
        ob_sync_hold();
    if (!ob_window_stop(w, ticket))
        ob_sync_abort(4);
    if (leader) {
        ob_collect(w->stopped, ticket, 1);
        if (__atomic_load_n(&hv_cpus_in_guest, __ATOMIC_ACQUIRE))
            ob_sync_abort(5);
        // Les douze sorties coopératives précèdent le rendez-vous m1n1.
        hv_rendezvous();
        u64 old = OB_WINDOW_PA + ((ticket - 1) & 1) * PAGE_SIZE;
        if (!ob_window_break(w, OB_WINDOW_IPA, old, old ^ PAGE_SIZE))
            ob_sync_abort(6);
    } else {
        while (!__atomic_load_n(&w->phase, __ATOMIC_ACQUIRE))
            if (__atomic_load_n(&ob_failed, __ATOMIC_ACQUIRE))
                ob_sync_hold();
    }
    if (!ob_window_flush(w, ticket))
        ob_sync_abort(7);
    if (leader) {
        ob_collect(w->flushed, ticket, 2);
        if (__atomic_load_n(&ob_failed, __ATOMIC_ACQUIRE) || !ob_window_publish(w, ticket))
            ob_sync_abort(8);
        __atomic_store_n(&ob_release, ticket, __ATOMIC_RELEASE);
    } else {
        while (__atomic_load_n(&ob_release, __ATOMIC_ACQUIRE) != ticket)
            if (__atomic_load_n(&ob_failed, __ATOMIC_ACQUIRE))
                ob_sync_hold();
    }
    __atomic_fetch_or(&hv_cpus_in_guest, BIT(cpu), __ATOMIC_ACQ_REL);
    return true;
}
