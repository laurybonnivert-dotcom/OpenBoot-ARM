/* Découverte GICv3 sous Windows PE. GICD_TYPER ne publie aucune LPI.
 * L'ITS décrit par la MADT reste inactif, sans table ni file de commandes. */
__attribute__((noinline, section(".ob_lab")))
static bool ob_winpe_probe(struct exc_info *ctx)
{
    u64 esr = ctx->esr;
    unsigned fault = FIELD_GET(ESR_ISS_DABORT_DFSC, esr);
    unsigned width = FIELD_GET(ESR_ISS_DABORT_SAS, esr);
    if (!vgic_inited || num_cpus != OB_VCPUS || !redistributors ||
        dist_base != DIST_BASE_42_BIT || redist_base != REDIST_BASE_42_BIT ||
        its_base != ITS_BASE_42_BIT || ob_vcpu(smp_id()) < 0 ||
        !(esr & ESR_ISS_DABORT_ISV) ||
#if OB_SPI == 857
        (width != 0 && width != 2 && width != 3) ||
#else
        (width != 2 && width != 3) ||
#endif
        !!(esr & ESR_ISS_DABORT_SF) != (width == 3) ||
        (esr & (ESR_ISS_DABORT_FnV | ESR_ISS_DABORT_S1PTR |
                ESR_ISS_DABORT_CM | ESR_ISS_DABORT_SSE)) ||
        fault < 4 || fault > 7 || (ctx->far & ((1u << width) - 1)))
        return false;

    u64 ipa = (((mrs(HPFAR_EL2) >> 4) & 0xffffffffffULL) << 12) | (ctx->far & 0xfff);
    struct hv_vgic_redist_addr frame;
    unsigned rt = FIELD_GET(ESR_ISS_DABORT_SRT, esr);
    bool write = esr & ESR_ISS_DABORT_WnR;
    u64 data = rt == 31 ? 0 : ctx->regs[rt];
#if OB_SPI == 857
    if (width == 0) {
        if (ipa != dist_base + 0x400 + OB_SPI)
            return false;
        u32 priority = (data & 0xff) << 8; // INTID 857, octet 1.
        if (!ob_dist_access(0x400 + (OB_SPI & ~3u), write, &priority))
            return false;
        if (!write && rt != 31)
            ctx->regs[rt] = (priority >> 8) & 0xff;
        return true;
    }
    // XHC1 est une source de niveau fixe. Aucun autre SPI dans ce profil.
    if (width == 2 && ipa == dist_base + 0xc00 + 4*(OB_SPI / 16)) {
        if (write && (data & (2u << (2*(OB_SPI % 16)))))
            return false;
        if (!write && rt != 31)
            ctx->regs[rt] = 0;
        return true;
    }
#endif
    // Le seul SPI câblé du banc est destiné au primaire.
    // Les autres routes ne sont pas implémentées (RAZ/WI).
    if (width == 3 && ipa >= dist_base + 0x6100 && ipa < dist_base + 0x8000) {
        if (write && ipa == dist_base + 0x6000 + 8 * OB_SPI && data)
            return false;
        if (!write && rt != 31)
            ctx->regs[rt] = 0;
        return true;
    }
    // État initial du groupe 1. Les SPI absents sont réservés à zéro.
    if (width == 2 && ipa >= dist_base + 0x84 && ipa < dist_base + 0x100) {
        u32 mask = ipa == dist_base + 0x80 + 4 * (OB_SPI / 32) ? BIT(OB_SPI % 32) : 0;
        if (write && mask && !(data & mask))
            return false;
        if (!write && rt != 31)
            ctx->regs[rt] = mask;
        return true;
    }
    if (write)
        return false;
    u32 value;
    if (ipa >= its_base + 0x100 && ipa < its_base + 0x140)
        value = 0; // GITS_BASER[0..7], accès de 32 ou 64 bits
    else if (width != 2)
        return false;
    else if (ipa == its_base)
        value = BIT(31); // GITS_CTLR.Quiescent
    else if (ipa == dist_base + 0xffe8)
        value = 3 << 4; // GICD_PIDR2.ArchRev
    else if (ipa == dist_base + 8 || ipa == dist_base + 0xc)
        value = 0; // IIDR et TYPER2
    else if (hv_vgic_redist_decode(ipa, redist_base, num_cpus, &frame)) {
        switch (frame.reg) {
            case 0xffe8:
                value = 3 << 4;
                break;
            case 4:
                value = 0;
                break;
            case 8:
            case 12:
                value = redistributors[frame.cpu].rd_region.gicr_type_reg >>
                        (frame.reg == 12 ? 32 : 0);
                break;
            default:
                return false;
        }
    } else
        return false;

    if (rt != 31)
        ctx->regs[rt] = value;
    return true;
}
