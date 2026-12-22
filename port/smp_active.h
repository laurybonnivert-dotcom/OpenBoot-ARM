/* Dernier arbitrage avant de publier le CPU. Une seule entrée par secondaire. */
OB_TIME static bool ob_admit_secondary(void)
{
    int cpu = smp_id();
    if (cpu < 0 || cpu >= MAX_CPUS || cpu == boot_cpu_idx)
        return false;
    /* Horodatage distinct de celui du primaire, qui peut encore attendre l'ACK. */
    ob_admitted_at[cpu] = ob_now();
    return ob_claim(cpu);
}

OB_TIME static bool ob_commit(int cpu)
{
    return !ob_expire(cpu) && ob_move(&ob_gates[cpu], OB_ADMITTED, OB_COMMITTED);
}

/* Appelé sur la pile EL2 déjà sauvegardée. Aucun retrait forcé après commit. */
OB_TIME void ob_finish_entry(void)
{
    if (chip_id == T6040 && smp_id() != boot_cpu_idx && !ob_enter_checked())
        hv_quarantine_park();
}
