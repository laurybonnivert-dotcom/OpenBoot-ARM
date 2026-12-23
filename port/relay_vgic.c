#include "aic_regs.h"

/* Profil de laboratoire uniquement. Inclus dans hv_vgic.c pour accéder au
 * distributeur. Une liaison de niveau, configurée avant le premier événement. */
static struct ob_relay mailbox;
static u32 source_irq, guest_spi;

static u32 ob_online_mask(void)
{
    u32 mask = 0;
    for (unsigned uid = 0; uid < OB_VCPUS; ++uid)
        if (ob_spi_online(ob_host_cpu(uid)))
            mask |= BIT(uid);
    return mask;
}

__attribute__((used, retain, noinline))
bool ob_spi_bind(u32 hw, u32 spi, u64 affinity, u8 priority)
{
    struct ob_spi_target target;
    if (guest_spi || chip_id != T6040 || !aic || aic->version != 3 ||
        hw >= aic->nr_irq || hw >= aic->max_irq || !distributor ||
        !valid(hw, spi) ||
        ob_irouter_plan(0x6000 + spi * 8, 8, affinity, ob_online_mask(), &target) ||
        !hv_irq_route_register(hw, spi, true))
        return false;

    source_irq = hw;
    guest_spi = spi;
    distributor->gicd_interrupt_router_regs[spi - 32] = affinity;
    distributor->gicd_interrupt_set_enable_regs[spi / 32] |= BIT(spi % 32);
    u32 shift = 8 * (spi % 4);
    u32 *word = &distributor->gicd_interrupt_priority_regs[spi / 4];
    *word = (*word & ~(0xffu << shift)) | ((u32)priority << shift);
    return true;
}

bool ob_spi_bound(u32 spi)
{
    return guest_spi && spi == guest_spi;
}

bool ob_spi_can_enable(u32 spi)
{
    return !ob_spi_bound(spi) ||
           (!__atomic_load_n(&mailbox.token, __ATOMIC_ACQUIRE) && ob_spi_online(smp_id()));
}

/* L'exception locale sérialise la réservation et l'écriture du LR. */
void ob_spi_drain(void)
{
    if (!guest_spi || !__atomic_load_n(&mailbox.token, __ATOMIC_ACQUIRE) ||
        !hv_vgic3_irq_enabled(guest_spi))
        return;
    int lr = hv_vgic3_get_free_lr();
    if (lr < 0)
        return;
    u32 spi = ob_relay_take(&mailbox, smp_id(), ob_online_mask(), lr, hv_vgic3_num_lrs());
    if (spi)
        ob_inject_lr(lr, spi, hv_vgic3_get_priority(spi), false, true, false, 0);
}

bool ob_spi_source(u32 reason)
{
    u32 hw = FIELD_GET(AIC_EVENT_NUM, reason);
    if (!guest_spi)
        return false;
    /* Le chemin générique conserve le numéro AIC sans route explicite.
     * Une autre ligne ne doit pas pouvoir produire le même SPI. */
    if (hw != source_irq)
        return hw == guest_spi && !hv_irq_route_from_hw(hw);
    if (FIELD_GET(AIC_EVENT_TYPE, reason) != AIC_EVENT_TYPE_HW ||
        FIELD_GET(AIC_EVENT_DIE, reason))
        return true;
    aic_set_mask(hw, true);
    if (!hv_vgic3_irq_enabled(guest_spi))
        return true;
    u64 affinity = distributor->gicd_interrupt_router_regs[guest_spi - 32];
    int host = ob_relay_offer(&mailbox, hw, guest_spi, affinity, ob_online_mask());
    if (host == smp_id())
        ob_spi_drain();
    else if (host >= 0)
        smp_send_ipi(host);
    return true;
}

/* Seul l'EOIR logiciel ayant trouvé un LR actif peut terminer le relais. */
void ob_spi_end(u32 spi, bool enabled)
{
    if (ob_relay_eoi(&mailbox, smp_id(), spi, source_irq) && enabled &&
        ob_spi_online(smp_id()))
        aic_set_mask(source_irq, false);
}
