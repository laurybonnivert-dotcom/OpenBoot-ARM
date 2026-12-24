/* Trame locale de 128 Kio, SGI 0..15 et PPI du minuteur.
 * GICR_TYPER reste lisible sur toutes les trames pour la découverte. */
#define OB_PRIVATE (0xffffu | BIT(OB_PPI))

OB_DIST_FN u32 ob_local_enabled(void)
{
    int cpu = ob_vcpu(smp_id());
    if (cpu < 0 || !redistributors || cpu >= num_cpus ||
        !(__atomic_load_n(&ob_dist_ctl, __ATOMIC_ACQUIRE) & 2))
        return 0;
    vgicv3_redistributor_sgi_region_t *s = &redistributors[cpu].sgi_region;
    return s->gicr_isenabler0 & s->gicr_igroupr0;
}

OB_DIST_FN bool ob_gicr_access(struct exc_info *ctx)
{
    u64 esr = ctx->esr;
    u32 fault = FIELD_GET(ESR_ISS_DABORT_DFSC, esr);
    if (!vgic_inited || !redistributors || redist_base != REDIST_BASE_42_BIT ||
        num_cpus != OB_VCPUS || !(esr & ESR_ISS_DABORT_ISV) ||
        FIELD_GET(ESR_ISS_DABORT_SAS, esr) != 2 || fault < 4 || fault > 7 ||
        (esr & (ESR_ISS_DABORT_SF | ESR_ISS_DABORT_FnV | ESR_ISS_DABORT_S1PTR |
                ESR_ISS_DABORT_CM | ESR_ISS_DABORT_SSE)))
        return false;
    u64 ipa = (((mrs(HPFAR_EL2) >> 4) & 0xffffffffffULL) << 12) | (ctx->far & 0xfff);
    struct hv_vgic_redist_addr f;
    if ((ipa & 3) || !hv_vgic_redist_decode(ipa, redist_base, num_cpus, &f) ||
        ob_host_cpu(f.cpu) != smp_id())
        return false;
    unsigned rt = FIELD_GET(ESR_ISS_DABORT_SRT, esr);
    bool write = esr & ESR_ISS_DABORT_WnR;
    u32 val = rt == 31 ? 0 : (u32)ctx->regs[rt];
    vgicv3_redistributor_sgi_region_t *s = &redistributors[f.cpu].sgi_region;
    switch (f.reg) {
        case GIC_REDIST_CTLR:
            val = 0; // Pas de LPI ni d'écriture différée.
            break;
        case GIC_REDIST_WAKER:
            if (write && (val & BIT(1)))
                return false; // Pas de mise en veille simulée.
            if (write)
                redistributors[f.cpu].rd_region.gicr_wake_reg = 0;
            val = redistributors[f.cpu].rd_region.gicr_wake_reg;
            break;
        case GIC_REDIST_ISPENDR0:
        case GIC_REDIST_ICPENDR0:
        case GIC_REDIST_ISACTIVER0:
        case GIC_REDIST_ICACTIVER0:
            if (write && f.reg >= GIC_REDIST_ISACTIVER0)
                return false;
            val = ob_sgi_state(f.reg, write, val);
            break;
        case GIC_REDIST_IGROUPR0:
            if (write)
                s->gicr_igroupr0 = val & OB_PRIVATE;
            val = s->gicr_igroupr0;
            break;
        case GIC_REDIST_ISENABLER0:
        case GIC_REDIST_ICENABLER0:
            if (write) {
                if (f.reg == GIC_REDIST_ISENABLER0)
                    s->gicr_isenabler0 |= val & OB_PRIVATE;
                else
                    s->gicr_isenabler0 &= ~val;
            }
            val = s->gicr_isenabler0;
            break;
        case GIC_REDIST_IPRIORITYR0 ... GIC_REDIST_IPRIORITYR7: {
            unsigned n = (f.reg - GIC_REDIST_IPRIORITYR0) / 4;
            u32 *word = n < 4 ? &s->gicr_sgi_ipriority_reg[n] : &s->gicr_ppi_ipriority_reg[n-4];
            if (write)
                *word = val & (n < 4 ? 0xf8f8f8f8u : n == 4 ? 0xf800u : 0);
            val = *word;
            break;
        }
        default:
            return false;
    }
    if (!write && rt != 31)
        ctx->regs[rt] = val;
    return true;
}
