/* Laboratoire EL2, une seule fenêtre et un seul coordinateur.
 * Appeler uniquement à la sortie de l’invité. Garder les participants
 * en EL2 jusqu’à la publication, même si une confirmation manque. */
#include "topology.h"
#define OB_S2_FN __attribute__((used, retain, noinline, section(".ob_lab")))
struct ob_window {
    u64 generation, phase;
    u64 stopped[OB_VCPUS], flushed[OB_VCPUS];
    u64 ipa, next;
};

OB_S2_FN bool ob_window_stop(struct ob_window *w, u64 generation)
{
    int cpu = ob_vcpu(smp_id());
    if (cpu < 0 || !generation || __atomic_load_n(&w->phase, __ATOMIC_ACQUIRE) ||
        generation != w->generation + 1)
        return false;
    sysop("dsb ish");
    __atomic_store_n(&w->stopped[cpu], generation, __ATOMIC_RELEASE);
    return true;
}

OB_S2_FN bool ob_window_break(struct ob_window *w, u64 ipa, u64 old, u64 next)
{
    u64 desc;
    u8 shift;
    if (smp_id() != boot_cpu_idx || w->phase || !next || !old || old == next ||
        ((ipa | old | next) & (PAGE_SIZE - 1)) || (next >> 44) ||
        !hv_stage2_get_leaf(ipa, &desc, &shift) || shift != 14 ||
        desc != (old | PTE_ATTRIBUTES | PTE_VALID | FIELD_PREP(PTE_TYPE, PTE_PAGE)))
        return false;
    u64 generation = w->generation + 1;
    if (!generation)
        return false;
    for (unsigned i = 0; i < OB_VCPUS; ++i)
        if (__atomic_load_n(&w->stopped[i], __ATOMIC_ACQUIRE) != generation)
            return false;
    if (!hv_window_map_page(ipa, 0))
        return false;
    hv_window_sync(false);
    w->ipa = ipa;
    w->next = next;
    w->generation = generation;
    __atomic_store_n(&w->phase, 1, __ATOMIC_RELEASE);
    return true;
}

OB_S2_FN bool ob_window_flush(struct ob_window *w, u64 generation)
{
    int cpu = ob_vcpu(smp_id());
    if (cpu < 0 || __atomic_load_n(&w->phase, __ATOMIC_ACQUIRE) != 1 ||
        generation != w->generation)
        return false;
    // Chaque moteur exécute sa propre invalidation, sans purge Python.
    hv_window_sync(true);
    __atomic_store_n(&w->flushed[cpu], generation, __ATOMIC_RELEASE);
    return true;
}

OB_S2_FN bool ob_window_publish(struct ob_window *w, u64 generation)
{
    u64 desc;
    u8 shift;
    if (smp_id() != boot_cpu_idx || w->phase != 1 || generation != w->generation)
        return false;
    for (unsigned i = 0; i < OB_VCPUS; ++i)
        if (__atomic_load_n(&w->flushed[i], __ATOMIC_ACQUIRE) != generation)
            return false;
    if (hv_stage2_get_leaf(w->ipa, &desc, &shift) || !hv_window_map_page(w->ipa, w->next))
        return false;
    hv_window_sync(false);
    if (!hv_stage2_get_leaf(w->ipa, &desc, &shift) || shift != 14 ||
        desc != (w->next | PTE_ATTRIBUTES | PTE_VALID | FIELD_PREP(PTE_TYPE, PTE_PAGE)))
        return false;
    __atomic_store_n(&w->phase, 0, __ATOMIC_RELEASE);
    return true;
}
