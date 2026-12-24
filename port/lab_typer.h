/* Découverte en lecture seule. La source est le tableau initialisé par
 * hv_vgicv3_init, avec le même décodage de trame que le vGIC. */
__attribute__((noinline, section(".ob_lab")))
bool ob_read_typer(struct exc_info *ctx)
{
    u64 esr = ctx->esr;
    u32 fault = FIELD_GET(ESR_ISS_DABORT_DFSC, esr);
    if (!vgic_inited || !redistributors || redist_base != REDIST_BASE_42_BIT ||
        num_cpus != OB_VCPUS || ob_vcpu(smp_id()) < 0 ||
        !(esr & ESR_ISS_DABORT_ISV) || !(esr & ESR_ISS_DABORT_SF) ||
        FIELD_GET(ESR_ISS_DABORT_SAS, esr) != 3 || fault < 4 || fault > 7 ||
        (esr & (ESR_ISS_DABORT_WnR | ESR_ISS_DABORT_FnV | ESR_ISS_DABORT_S1PTR |
                ESR_ISS_DABORT_CM | ESR_ISS_DABORT_SSE)))
        return false;
    u64 ipa = (((mrs(HPFAR_EL2) >> 4) & 0xffffffffffULL) << 12) | (ctx->far & 0xfff);
    struct hv_vgic_redist_addr frame;
    if (!hv_vgic_redist_decode(ipa, redist_base, num_cpus, &frame) ||
        frame.reg != GIC_REDIST_TYPER)
        return false;
    unsigned rt = FIELD_GET(ESR_ISS_DABORT_SRT, esr);
    if (rt != 31)
        ctx->regs[rt] = redistributors[frame.cpu].rd_region.gicr_type_reg;
    return true;
}
