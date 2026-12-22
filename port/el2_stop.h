/* Inclus dans hv_exc.c pour le seul profil T6040 de simulation.
 * Ce chemin est appelé sous bhl, après hv_exc_entry(). */
#define REMAP_BOOT_ARGS
#define OB_LINKED
#define OB_LAB_TEXT __attribute__((noinline, section(".ob_lab")))
#include "el2_retry.c"

extern u32 hv_guest_quarantine_active;
volatile u64 retry_status;
volatile u32 ob_lab_armed;

OB_LAB_TEXT static bool ob_lab_dabort(struct exc_info *ctx)
{
    /* Hors du banc, laisser le comportement de la référence intact. */
    if (ob_lab_armed != 1)
        return hv_handle_dabort(ctx);

    if (retry_adt(ctx) && hv_handle_dabort(ctx))
        return true;

    /* Refus terminal sur l'unique CPU émulé. Ne jamais repasser par
     * hv_exc_exit, qui réinscrirait le CPU dans le masque invité. */
    sysop("msr daifset, 15");
    __atomic_store_n(&hv_guest_quarantine_active, 1, __ATOMIC_RELEASE);
    reg_set(SYS_IMP_APL_PMCR0, PERCPU(exc_entry_pmcr0_cnt));
    msr(CNTVOFF_EL2, stolen_time);
    spin_unlock(&bhl);
    hv_quarantine_guest();
}
