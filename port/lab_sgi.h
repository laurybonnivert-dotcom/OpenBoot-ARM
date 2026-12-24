/* Le numéro de trame ACPI est dense, les emplacements hôtes ne le sont pas. */
#include "topology.h"

__attribute__((noinline, section(".ob_lab")))
static void ob_sgi_send(u64 value)
{
    if (num_cpus != OB_VCPUS)
        return;
    bool others = value & BIT(40);
    u32 intid = (value >> 24) & 15;
    u64 affinity = (ICH_SGI_AFF3(value) << 32) | (ICH_SGI_AFF2(value) << 16) |
                   (ICH_SGI_AFF1(value) << 8);
    if (!others && ((value >> 44) & 15))
        return; // Aucun bloc Aff0 au-delà de 15 sur ce profil.
    for (unsigned vcpu = 0; vcpu < OB_VCPUS; ++vcpu) {
        int host = ob_host_cpu(vcpu);
        if (host < 0 || !ob_spi_online(host))
            continue;
        u64 mpidr = smp_get_mpidr(host);
        unsigned aff0 = mpidr & 255;
        if (others ? host == smp_id() :
            ((mpidr & 0xff00ffff00ULL) != affinity || aff0 >= 16 || !(value & BIT(aff0))))
            continue;
        if (host == smp_id())
            hv_vgic3_drain_sgi_mask(BIT(intid));
        else if (cpu_features && cpu_features->fast_ipi)
            hv_vgic3_queue_sgi(host, intid);
    }
}

/* Un SGI peut encore attendre dans le masque logiciel ou déjà occuper
 * un LR. Effacer sa demande ne doit pas annuler un traitement actif. */
__attribute__((noinline, section(".ob_lab")))
u32 ob_sgi_state(u32 reg, bool write, u32 value)
{
    u32 bits = value & 0xffff;
    bool active = reg == GIC_REDIST_ISACTIVER0 || reg == GIC_REDIST_ICACTIVER0;
    bool clear = write && reg == GIC_REDIST_ICPENDR0;
    if (clear)
        __atomic_fetch_and(&PERCPU(sgi_pending_mask), ~bits, __ATOMIC_ACQ_REL);
    else if (write && reg == GIC_REDIST_ISPENDR0)
        __atomic_fetch_or(&PERCPU(sgi_pending_mask), bits, __ATOMIC_RELEASE);
    u32 result = active ? 0 : __atomic_load_n(&PERCPU(sgi_pending_mask), __ATOMIC_ACQUIRE);
    for (int lr = 0; lr < hv_vgic3_num_lrs(); ++lr) {
        u64 v = hv_vgic3_read_lr(lr);
        u32 id = v & ICH_LR_VIRTUAL_MASK;
        if (id >= 16 || !(v & (active ? ICH_LR_STATE_ACTIVE : ICH_LR_STATE_PENDING)))
            continue;
        if (clear && (bits & BIT(id)))
            hv_vgic3_write_lr(lr, (v & ICH_LR_STATE_ACTIVE) ? v & ~ICH_LR_STATE_PENDING : 0);
        else
            result |= BIT(id);
    }
    return result;
}
