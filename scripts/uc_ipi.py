"""Ajouts au profil minuteur pour tester le transport IPI et les pièges ICC."""
fields = """
    void *ob_peer[16];
    uint64_t ob_route[16];
    unsigned ob_receiver, ob_pending, ob_rx, ob_ack, ob_tx, ob_miss;
"""
api = """
/* Relier des moteurs à l'arrêt, conservés vivants ensemble par le banc.
 * Après la connexion, seul ob_pending est partagé entre fils. */
UNICORN_EXPORT
int uc_ob_link(struct uc_struct *src, unsigned slot, uint64_t route, struct uc_struct *dst)
{
    CPUARMState *bus = src->cpu->env_ptr;
    CPUARMState *target = dst->cpu->env_ptr;
    if (slot >= 16 || bus->ob_peer[slot] || src == dst || target->ob_receiver)
        return 0;
    for (unsigned i = 0; i < 16; ++i)
        if (bus->ob_peer[i] && bus->ob_route[i] == route)
            return 0;
    target->ob_receiver = 1;
    bus->ob_peer[slot] = target;
    bus->ob_route[slot] = route;
    return 1;
}

UNICORN_EXPORT
unsigned uc_ob_count(struct uc_struct *uc, unsigned index)
{
    CPUARMState *env = uc->cpu->env_ptr;
    switch (index) {
    case 0: return env->ob_tx;
    case 1: return env->ob_miss;
    case 2: return env->ob_rx;
    case 3: return env->ob_ack;
    default: return __atomic_load_n(&env->ob_pending, __ATOMIC_ACQUIRE);
    }
}
"""
helpers = """
static void ob_send(CPUARMState *env, const ARMCPRegInfo *ri, uint64_t value)
{
    ++env->ob_tx;
    for (unsigned i = 0; i < 16; ++i) {
        CPUARMState *target = env->ob_peer[i];
        if (target && env->ob_route[i] == value) {
            __atomic_store_n(&target->ob_pending, 1, __ATOMIC_RELEASE);
            return;
        }
    }
    ++env->ob_miss;
}

static uint64_t ob_status(CPUARMState *env, const ARMCPRegInfo *ri)
{
    return __atomic_load_n(&env->ob_pending, __ATOMIC_ACQUIRE);
}

static void ob_ack(CPUARMState *env, const ARMCPRegInfo *ri, uint64_t value)
{
    if ((value & 1) && __atomic_exchange_n(&env->ob_pending, 0, __ATOMIC_ACQ_REL)) {
        ++env->ob_ack;
        if ((env->cp15.c14_timer[GTIMER_PHYS].ctl & 7) != 5)
            cpu_reset_interrupt(env_cpu(env), CPU_INTERRUPT_FIQ);
    }
}

void ob_poll_ipi(CPUARMState *env)
{
    if (ob_status(env, NULL) && !(env_cpu(env)->interrupt_request & CPU_INTERRUPT_FIQ)) {
        ++env->ob_rx;
        cpu_interrupt(env_cpu(env), CPU_INTERRUPT_FIQ);
    }
}

/* Les valeurs et effets ICC sont fournis par m1n1. Le moteur ne fait
 * que produire le syndrome MRS/MSR à partir des instructions EL1. */
static CPAccessResult ob_icc(CPUARMState *env, const ARMCPRegInfo *ri, bool read)
{
    bool group1 = ri->crm == 12 && (ri->opc2 <= 3 || ri->opc2 == 7);
    uint64_t trap = group1 ? (1ULL << 12) : (1ULL << 10);
    if (arm_current_el(env) == 1 && !arm_is_secure(env) &&
        (env->ob_ich_hcr & (trap | 1)) == (trap | 1))
        return CP_ACCESS_TRAP_EL2;
    return CP_ACCESS_TRAP_UNCATEGORIZED;
}
"""
regs = """
    { .name = "OB_IPI_RR", .state = ARM_CP_STATE_AA64,
      .opc0 = 3, .opc1 = 5, .crn = 15, .crm = 0, .opc2 = 1,
      .access = PL2_W, .type = ARM_CP_NO_RAW, .writefn = ob_send },
    { .name = "OB_IPI_SR", .state = ARM_CP_STATE_AA64,
      .opc0 = 3, .opc1 = 5, .crn = 15, .crm = 1, .opc2 = 1,
      .access = PL2_RW, .type = ARM_CP_NO_RAW, .readfn = ob_status, .writefn = ob_ack },
"""
for name, crn, crm, op, access in [
        ('PMR', 4, 6, 0, 'RW'), ('RPR', 12, 11, 3, 'R'),
        ('IAR1', 12, 12, 0, 'R'), ('EOIR1', 12, 12, 1, 'W'),
        ('BPR1', 12, 12, 3, 'RW'), ('CTLR', 12, 12, 4, 'RW'),
        ('SRE', 12, 12, 5, 'RW'), ('IGRPEN1', 12, 12, 7, 'RW')]:
    regs += f'''    {{ .name = "ICC_{name}_EL1", .state = ARM_CP_STATE_AA64,
      .opc0 = 3, .opc1 = 0, .crn = {crn}, .crm = {crm}, .opc2 = {op},
      .access = PL1_{access}, .type = ARM_CP_CONST, .accessfn = ob_icc }},
'''
