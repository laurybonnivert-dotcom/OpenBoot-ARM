/* Interface CPU GICv2 minimale du FD de laboratoire, sur le CPU de démarrage.
 * L'IPA de cette page n'a pas de traduction de second niveau. */
#define OB_GICC_IPA 0xf30000000ULL

static u32 ob_ctlr, ob_pmr, ob_bpr;

static void ob_gicc_mask(void)
{
    u32 priority = (ob_ctlr & 1) ? ob_pmr : 0;
    u64 vmcr = mrs(ICH_VMCR_EL2);
    msr(ICH_VMCR_EL2, (vmcr & ~(0xffULL << 24)) | ((u64)priority << 24));
    sysop("isb");
    hv_vgic3_update_vi();
}

static bool ob_gicc_access(struct exc_info *ctx)
{
    u64 esr = ctx->esr;
    u32 fault = FIELD_GET(ESR_ISS_DABORT_DFSC, esr);
    if (!(esr & ESR_ISS_DABORT_ISV) || FIELD_GET(ESR_ISS_DABORT_SAS, esr) != 2 ||
        (esr & (ESR_ISS_DABORT_FnV | ESR_ISS_DABORT_S1PTR | ESR_ISS_DABORT_CM |
                ESR_ISS_DABORT_SSE | ESR_ISS_DABORT_SF)) ||
        fault < 4 || fault > 7 || smp_id() != boot_cpu_idx ||
        ((mrs(HPFAR_EL2) >> 4) & 0xffffffffffULL) != (OB_GICC_IPA >> 12))
        return false;

    unsigned rt = FIELD_GET(ESR_ISS_DABORT_SRT, esr);
    bool write = esr & ESR_ISS_DABORT_WnR;
    u32 data = rt == 31 ? 0 : (u32)ctx->regs[rt];
    switch (ctx->far & 0xfff) {
        case 0x00:
            if (write) {
                ob_ctlr = data & 1;
                ob_gicc_mask();
            } else
                data = ob_ctlr;
            break;
        case 0x04:
            if (write) {
                ob_pmr = data & 0xff;
                ob_gicc_mask();
            } else
                data = ob_pmr;
            break;
        case 0x08:
            if (write)
                ob_bpr = data & 7;
            else
                data = ob_bpr;
            break;
        case 0x0c:
            if (write)
                return false;
            data = (ob_ctlr & 1) ? hv_vgic3_do_iar1() : 1023;
            break;
        case 0x10:
            if (!write || data != 89)
                return false;
            hv_vgic3_do_eoir1(data);
            break;
        default:
            return false;
    }
    if (!write && rt != 31)
        ctx->regs[rt] = data;
    return true;
}
