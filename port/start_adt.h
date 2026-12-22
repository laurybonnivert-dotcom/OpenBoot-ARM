/* Profil J614s de laboratoire uniquement, avant le premier ERET. */
__attribute__((noinline, section(".ob_lab")))
static void ob_publish_adt(u64 ipa, u64 pa, u64 size)
{
    const u64 limit = BIT(44);
    if (!pa || !size || ((ipa | pa | size) & (SZ_16K - 1)) ||
        size > limit || pa > limit - size || ipa > limit - size ||
        hv_map_hw(ipa, pa, size) != 0)
        goto stop;

    /* Contrôler aussi les descripteurs produits avant de lancer Mu. */
    for (u64 off = 0; off < size; off += SZ_16K) {
        u64 desc;
        u8 shift;
        if (!hv_stage2_get_leaf(ipa + off, &desc, &shift))
            goto stop;
        if (shift == 14 && desc == ((pa + off) | 0x7ff))
            continue;
        if (shift == 25 && (((ipa + off) ^ (pa + off)) & (BIT(25) - 1)) == 0 &&
            desc == (((pa + off) & ~(BIT(25) - 1)) | 0x7fd))
            continue;
        goto stop;
    }
    return;

stop:
    sysop("msr daifset, 15");
    msr(CNTP_CTL_EL0, 0);
    hv_started_cpus[boot_cpu_idx] = false;
    hv_quarantine_guest();
}
