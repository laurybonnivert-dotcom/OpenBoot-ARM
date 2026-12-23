/* Laboratoire T6040 sans VHE. CNTP est le minuteur de l'invité.
 * Le modèle ne produit aucune pulsation du minuteur de surveillance EL2. */
#include "topology.h"
#define OB_TIMER_PPI 17u

struct ob_gicc {
    u32 ctlr, pmr, bpr;
    bool pending;
};

/* Indexer par emplacement hôte, y compris les emplacements 12 et 13. */
static struct ob_gicc ob_banks[MAX_CPUS];

static void ob_timer_drain(struct ob_gicc *bank)
{
    if (!bank->pending || !ob_spi_online(smp_id()))
        return;
    int count = hv_vgic3_num_lrs();
    int lr = hv_vgic3_get_free_lr();
    if (lr < 0 || lr >= count)
        return;
    for (int i = 0; i < count; ++i) {
        u64 v = hv_vgic3_read_lr(i);
        if ((v >> ICH_LR_STATE_SHIFT) && (v & ICH_LR_VIRTUAL_MASK) == OB_TIMER_PPI)
            return;
    }
    bank->pending = false;
    hv_vgic3_inject_irq(OB_TIMER_PPI, 0x80, false, true, false, 0);
}

static bool ob_timer_fiq(void)
{
    u64 ctl = mrs(CNTP_CTL_EL0);
    if ((ctl & (CNTx_CTL_ENABLE | CNTx_CTL_ISTATUS | CNTx_CTL_IMASK)) !=
        (CNTx_CTL_ENABLE | CNTx_CTL_ISTATUS))
        return false;
    /* Mu vérifie ISTATUS après son EOIR puis programme la prochaine échéance. */
    msr(CNTP_CTL_EL0, ctl | CNTx_CTL_IMASK);
    sysop("isb");
    int cpu = smp_id();
    if (ob_vcpu(cpu) >= 0 && ob_spi_online(cpu)) {
        struct ob_gicc *bank = &ob_banks[cpu];
        bank->pending = true;
        ob_timer_drain(bank);
    }
    return true;
}
