/* Le décodeur de m1n1 a déjà traité le registre. Le profil de laboratoire
 * utilise CNTP_EL0 sans VHE et son chemin dédié de réinjection. */
static bool ob_icc_complete(struct exc_info *ctx)
{
    u64 reg = ctx->esr & (ESR_ISS_MSR_OP0 | ESR_ISS_MSR_OP1 | ESR_ISS_MSR_OP2 |
                          ESR_ISS_MSR_CRn | ESR_ISS_MSR_CRm);
    switch (reg) {
        case SYSREG_ISS(ICC_EOIR1_EL1):
            ob_spi_drain();
            if (ob_vcpu(smp_id()) >= 0)
                ob_timer_drain(&ob_banks[smp_id()]);
            return true;
        case SYSREG_ISS(ICC_SRE_EL1):
        case SYSREG_ISS(ICC_PMR_EL1):
        case SYSREG_ISS(ICC_CTLR_EL1):
        case SYSREG_ISS(ICC_BPR1_EL1):
        case SYSREG_ISS(ICC_RPR_EL1):
        case SYSREG_ISS(ICC_IAR1_EL1):
        case SYSREG_ISS(ICC_IGRPEN1_EL1):
            return true;
        default:
            return false;
    }
}
