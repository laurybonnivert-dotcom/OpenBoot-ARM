/* GICD de compatibilité du FD 36 bits. Seuls le minuteur local 17 et
 * la ligne de niveau 89 (CPU 0) ont une source dans ce profil. */
#define OB_DIST_FN __attribute__((noinline, section(".ob_lab")))
#define OB_PPI 17u
#define OB_SPI 89u
static u32 ob_dist_ctl, ob_spi_set, ob_target;
static struct {
    u32 enabled;
    u8 priority;
} ob_ppi[MAX_CPUS];

OB_DIST_FN static void ob_dist_update(void)
{
    u32 *word = &distributor->gicd_interrupt_set_enable_regs[OB_SPI / 32];
    u32 mask = BIT(OB_SPI % 32);
    bool enable = ob_spi_set && ob_target && ob_dist_ctl;
    if (!!(*word & mask) == enable)
        return;
    if (enable) {
        *word |= mask;
        if (ob_spi_can_enable(OB_SPI))
            aic_set_mask(source_irq, false);
        ob_spi_drain();
    } else {
        *word &= ~mask;
        aic_set_mask(source_irq, true);
    }
}

OB_DIST_FN bool ob_dist_timer(u8 *priority)
{
    int cpu = smp_id();
    if (ob_vcpu(cpu) < 0 || !__atomic_load_n(&ob_dist_ctl, __ATOMIC_ACQUIRE) ||
        !ob_ppi[cpu].enabled)
        return false;
    *priority = ob_ppi[cpu].priority;
    return true;
}

OB_DIST_FN bool ob_dist_access(u32 off, bool write, u32 *value)
{
    int cpu = smp_id();
    if (!distributor || !ob_spi_bound(OB_SPI) || ob_vcpu(cpu) < 0 || (off & 3))
        return false;
    u32 input = *value;
    *value = 0;
    if (off == 0) {
        if (write) {
            if (cpu != boot_cpu_idx)
                return false;
            __atomic_store_n(&ob_dist_ctl, input & 1, __ATOMIC_RELEASE);
            ob_dist_update();
        } else
            *value = __atomic_load_n(&ob_dist_ctl, __ATOMIC_ACQUIRE);
    } else if (off == 4 && !write) {
        *value = 31; // 1020 identifiants, les lignes absentes restent à zéro.
    } else if (off >= 0x100 && off < 0x200) {
        unsigned n = (off & 0x7f) / 4;
        bool enable = off < 0x180;
        if (!n) {
            if (write && (input & BIT(OB_PPI)))
                ob_ppi[cpu].enabled = enable;
            *value = ob_ppi[cpu].enabled ? BIT(OB_PPI) : 0;
        } else if (n == OB_SPI / 32) {
            if (write && (input & BIT(OB_SPI % 32))) {
                if (cpu != boot_cpu_idx)
                    return false;
                ob_spi_set = enable;
                ob_dist_update();
            }
            *value = ob_spi_set ? BIT(OB_SPI % 32) : 0;
        }
    } else if (off >= 0x400 && off < 0x7fc) {
        unsigned n = (off - 0x400) / 4;
        if (n == OB_PPI / 4) {
            if (write)
                ob_ppi[cpu].priority = (input >> 8) & 0xf8;
            *value = (u32)ob_ppi[cpu].priority << 8;
        } else if (n == OB_SPI / 4) {
            u32 *word = &distributor->gicd_interrupt_priority_regs[n];
            if (write) {
                if (cpu != boot_cpu_idx)
                    return false;
                *word = (*word & ~0xff00u) | (input & 0xf800);
            }
            *value = *word & 0xf800;
        }
    } else if (off >= 0x800 && off < 0xbfc) {
        // Mu recopie la cible de démarrage sur les SPI. Seul le CPU 0
        // reçoit le SPI 89. Aucun routage sur huit bits vers les 12 CPU.
        if (off < 0x820) {
            if (write || cpu != boot_cpu_idx)
                return false;
            *value = 0x01010101;
        } else if (off == 0x800 + (OB_SPI & ~3u)) {
            if (write) {
                if (cpu != boot_cpu_idx || (input & 0xfe00))
                    return false;
                ob_target = input & 0x100;
                ob_dist_update();
            }
            *value = ob_target;
        }
    } else
        return false;
    return true;
}
