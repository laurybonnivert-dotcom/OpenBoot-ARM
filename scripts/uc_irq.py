"""Entrée physique IRQ pour le moteur ARM64 de laboratoire, hors VIRQ."""
import hashlib
from pathlib import Path
import sys

source = Path(sys.argv[1])/'src/qemu/target/arm/unicorn_aarch64.c'
digest = '57c09380424e6f06724c6e45901c1ddf1124db30d9e22cca2fa3116578379b51'
extension = """
/* Banc monocoeur. Appel synchrone depuis le modèle de périphérique. */
UNICORN_EXPORT
void uc_ob_irq(struct uc_struct *uc, int level)
{
    if (level)
        cpu_interrupt(uc->cpu, CPU_INTERRUPT_HARD);
    else
        cpu_reset_interrupt(uc->cpu, CPU_INTERRUPT_HARD);
}
"""
ipi = Path(sys.argv[1]).name in ('uc-ipi', 'uc-sgi', 'uc-multi', 'uc-winpe')
timer = ipi or Path(sys.argv[1]).name == 'uc-timer'
if ipi:
    import uc_ipi
    extension += uc_ipi.api
    if Path(sys.argv[1]).name in ('uc-multi', 'uc-winpe'):
        # Plusieurs émetteurs vers un même bit IPI atomique, câblés avant exécution.
        extension = extension.replace(' || target->ob_receiver', '')
        # Des moteurs distincts accèdent à la même RAM. Garder les RMW LSE
        # atomiques dans TCG, y compris face à la consommation par le destinataire.
        tcg_file = Path(sys.argv[1]) / 'src/qemu/accel/tcg/translate-all.c'
        original = 'tcg_ctx->tb_cflags = cflags;'
        parallel = 'tcg_ctx->tb_cflags = cflags | CF_PARALLEL;'
        text = tcg_file.read_text()
        intact = text.replace(parallel, original)
        if hashlib.sha256(intact.encode()).hexdigest() != (
                'd9e5abf75d9305ff96f50f8626f956893aba6c1c1b6b9a1bc365481a0015c19a'):
            raise ValueError('traducteur TCG inconnu')
        if text == intact:
            tcg_file.write_text(intact.replace(original, parallel))
if timer:
    extension += """
/* Budget du banc. Le compteur, le seuil et les masques décident du moment. */
UNICORN_EXPORT
void uc_ob_ticks(struct uc_struct *uc, unsigned budget)
{
    CPUARMState *env = uc->cpu->env_ptr;
    env->ob_ticks = budget;
}
"""
legacy = extension
if timer:
    extension += """
/* Armer une perte unique ou lire le seuil du signal effectivement perdu. */
UNICORN_EXPORT
uint64_t uc_ob_loss(struct uc_struct *uc, unsigned arm)
{
    CPUARMState *env = uc->cpu->env_ptr;
    if (arm)
        env->ob_drop = true;
    return env->ob_lost_cval;
}
"""
text = source.read_text()
base = text.removesuffix(extension) if text.endswith(extension) else text.removesuffix(legacy)
if hashlib.sha256(base.encode()).hexdigest() != digest:
    raise ValueError('interface ARM64 Unicorn inconnue')
if text != base+extension:
    source.write_text(base+extension)


def replace(name, digest, marker, replacement, prior=None):
    """N'étendre que les deux fichiers connus, sans empiler les ajouts."""
    file = source.with_name(name)
    current = file.read_text()
    original = current.replace(replacement, marker, 1)
    if prior and current == original:
        original = current.replace(prior, marker, 1)
    if original.count(marker) != 1 or hashlib.sha256(original.encode()).hexdigest() != digest:
        raise ValueError(f'Unicorn ARM64 inattendu dans {name}')
    if original == current or (prior and current == original.replace(marker, prior)):
        file.write_text(original.replace(marker, replacement))


# Ce profil utilise l'interface logicielle de m1n1. Les registres ICH sont
# propres au CPU et ne pilotent jamais directement VI, qui dépend de HCR_EL2.
line = '    uint32_t irq_line_state;'
fields = '    uint64_t ob_lr[8], ob_vmcr, ob_ich_hcr;\n' + (
    '    unsigned ob_ticks;\n' if timer else '')
if ipi:
    fields += uc_ipi.fields
fault = '    bool ob_drop;\n    uint64_t ob_lost_cval;\n' if timer else ''
winpe = Path(sys.argv[1]).name == 'uc-winpe'
gate = '    bool ob_cntv_ack;\n' if winpe else ''
replace('cpu.h', '06adbe85ff2f82ccb81043c7b4c02ace765fa7b02b155114610532bc7b67508e',
        line, fields+fault+gate+line, fields+fault+line if winpe else fields+line if timer else None)

registers = """
static uint64_t ob_elrsr(CPUARMState *env, const ARMCPRegInfo *ri)
{
    uint64_t free_mask = 0;
    for (unsigned i = 0; i < 8; ++i)
        if (!(env->ob_lr[i] >> 62))
            free_mask |= 1U << i;
    return free_mask;
}

"""
marker = 'static const ARMCPRegInfo el2_v8_cp_reginfo[] = {\n'

if ipi:
    helpers = uc_ipi.helpers
    extra = ''
    if Path(sys.argv[1]).name in ('uc-sgi', 'uc-multi', 'uc-winpe'):
        helpers = helpers.replace('bool group1 = ri->crm == 12 && (ri->opc2 <= 3 || ri->opc2 == 7);',
                                  'bool group1 = (ri->crm == 11 && ri->opc2 == 5) || '
                                  '(ri->crm == 12 && (ri->opc2 <= 3 || ri->opc2 == 7));')
        extra = """
    { .name = "ICC_SGI1R_EL1", .state = ARM_CP_STATE_AA64,
      .opc0 = 3, .opc1 = 0, .crn = 12, .crm = 11, .opc2 = 5,
      .access = PL1_W, .type = ARM_CP_CONST, .accessfn = ob_icc },
"""
    registers += helpers + marker + uc_ipi.regs + extra
else:
    registers += marker
for name, crm, op2, field in [
        ('HCR', 11, 0, 'ob_ich_hcr'), ('VTR', 11, 1, None),
        ('ELRSR', 11, 5, None), ('VMCR', 11, 7, 'ob_vmcr'),
        *((f'LR{i}', 12, i, f'ob_lr[{i}]') for i in range(8))]:
    if field:
        access = f'.access = PL2_RW, .fieldoffset = offsetof(CPUARMState, {field})'
    elif name == 'VTR':
        access = '.access = PL2_R, .type = ARM_CP_CONST, .resetvalue = 7'
    else:
        access = '.access = PL2_R, .type = ARM_CP_NO_RAW, .readfn = ob_elrsr'
    registers += f'''    {{ .name = "ICH_{name}_EL2", .state = ARM_CP_STATE_AA64,
      .opc0 = 3, .opc1 = 4, .crn = 12, .crm = {crm}, .opc2 = {op2},
      {access} }},
'''

if timer:
    # Unicorn 2.1.4 désactive les écritures CTL et CVAL dans gt_*_write.
    # Contrôler à chaque frontière de bloc pendant la fenêtre d'essai.
    # Migrer le profil qui utilisait ISTATUS comme indicateur de livraison.
    # Tant que la source est échue et non masquée, réessayer si la ligne est basse.
    old_poll = """    if ((gt->ctl & 7) == 1 && gt_get_countervalue(env) >= gt->cval) {
        gt->ctl |= 4;"""
    level_poll = """    if ((gt->ctl & 3) == 1 && !(env_cpu(env)->interrupt_request & CPU_INTERRUPT_FIQ) &&
        gt_get_countervalue(env) >= gt->cval) {
        gt->ctl |= 4;
        if (env->ob_drop) {
            env->ob_drop = false;
            env->ob_lost_cval = gt->cval;
            return;
        }"""
    insertions = {
        marker: registers,
        'static void gt_recalc_timer(ARMCPU *cpu, int timeridx)\n': '''
void ob_poll_timer(CPUARMState *env)
{
    ARMGenericTimer *gt = &env->cp15.c14_timer[GTIMER_PHYS];
''' + level_poll + '''
        env->ob_ticks--;
        cpu_interrupt(env_cpu(env), CPU_INTERRUPT_FIQ);
    }
}

static void gt_recalc_timer(ARMCPU *cpu, int timeridx)
''',
        '#if 0\n    trace_arm_gt_cval_write(timeridx, value);': '''    if (timeridx == GTIMER_PHYS) {
        env->cp15.c14_timer[timeridx].cval = value;
        env->cp15.c14_timer[timeridx].ctl &= ~4ULL;
        cpu_reset_interrupt(env_cpu(env), CPU_INTERRUPT_FIQ);
    }
#if 0
    trace_arm_gt_cval_write(timeridx, value);''',
        '    gt_recalc_timer(env_archcpu(env), timeridx);\n}\n\nstatic void gt_ctl_write': '''    if (timeridx == GTIMER_PHYS) {
        env->cp15.c14_timer[timeridx].ctl &= ~4ULL;
        cpu_reset_interrupt(env_cpu(env), CPU_INTERRUPT_FIQ);
    }
    gt_recalc_timer(env_archcpu(env), timeridx);
}

static void gt_ctl_write''',
        '#if 0\n    ARMCPU *cpu = env_archcpu(env);\n    uint32_t oldval': '''    if (timeridx == GTIMER_PHYS) {
        ARMGenericTimer *gt = &env->cp15.c14_timer[timeridx];
        gt->ctl = (value & 3) | ((value & 1) ? (gt->ctl & 4) : 0);
        if ((value & 3) != 1)
            cpu_reset_interrupt(env_cpu(env), CPU_INTERRUPT_FIQ);
    }
#if 0
    ARMCPU *cpu = env_archcpu(env);
    uint32_t oldval''',
    }
    recalc = 'static void gt_recalc_timer(ARMCPU *cpu, int timeridx)\n'
    if winpe:
        # Unicorn a neutralisé le réarmement du PMU avec le calcul du décalage.
        # Restaurer seulement le décalage, sans programmer d'IRQ de débordement.
        start = 'static void pmccntr_op_finish(CPUARMState *env)\n{\n'
        insertions[start] = start + """    if (pmu_counter_enabled(env, 31)) {
        uint64_t cycles = env->cp15.c15_ccnt_delta;
        if (env->cp15.c9_pmcr & PMCRD)
            cycles /= 64;
        env->cp15.c15_ccnt_delta = cycles - env->cp15.c15_ccnt;
    }
"""
        # Les deux seuils partagent une ligne FIQ. L'EL2 détermine la source.
        for key in insertions:
            insertions[key] = insertions[key].replace(
                'if (timeridx == GTIMER_PHYS)',
                'if (timeridx == GTIMER_PHYS || timeridx == GTIMER_VIRT)')
        insertions[recalc] = insertions[recalc].replace(
            '    ARMGenericTimer *gt = &env->cp15.c14_timer[GTIMER_PHYS];', """
    ARMGenericTimer *p = &env->cp15.c14_timer[GTIMER_PHYS];
    ARMGenericTimer *v = &env->cp15.c14_timer[GTIMER_VIRT];
    if (!((p->ctl | v->ctl) & 1))
        return;
    uint64_t now = gt_get_countervalue(env);
    uint64_t virt = now - env->cp15.cntvoff_el2;
    p->ctl = (p->ctl & 3) | ((p->ctl & 1) && now >= p->cval ? 4 : 0);
    v->ctl = (v->ctl & 3) | ((v->ctl & 1) && virt >= v->cval ? 4 : 0);
    ARMGenericTimer *gt = (p->ctl == 5) ? p : v;""").replace(
            'gt_get_countervalue(env) >= gt->cval', '(gt->ctl & 4)')
        previous_nt = insertions.copy()
        # Modèle sans VHE du banc. Le masque posé par le gestionnaire FIQ
        # coupe la ligne vers EL2, sans réécrire le masque du minuteur invité.
        # Windows peut réarmer via CVAL ou TVAL seuls.
        for key in insertions:
            insertions[key] = insertions[key].replace(
                '        env->cp15.c14_timer[timeridx].ctl &= ~4ULL;', '''
        if (timeridx == GTIMER_VIRT)
            env->ob_cntv_ack = false;
        env->cp15.c14_timer[timeridx].ctl &= ~4ULL;''').replace(
                '        gt->ctl = (value & 3)', '''
        if (timeridx == GTIMER_VIRT) {
            if (arm_current_el(env) == 2 && gt->ctl == 5 && (value & 3) == 3) {
                env->ob_cntv_ack = true;
                cpu_reset_interrupt(env_cpu(env), CPU_INTERRUPT_FIQ);
                return;
            }
            env->ob_cntv_ack = false;
        }
        gt->ctl = (value & 3)''')
        insertions[recalc] = insertions[recalc].replace(
            '    ARMGenericTimer *gt = (p->ctl == 5)', '''
    if (p->ctl != 5 && env->ob_cntv_ack)
        return;
    ARMGenericTimer *gt = (p->ctl == 5)''')
        read = '''    int timeridx = gt_virt_redir_timeridx(env);
    return env->cp15.c14_timer[timeridx].ctl;'''
        insertions[read] = read.replace('    return', '''    if (timeridx == GTIMER_VIRT && arm_current_el(env) == 2 && env->ob_cntv_ack)
        return env->cp15.c14_timer[timeridx].ctl | 2;
    return''')
else:
    insertions = {marker: registers}

helper = source.with_name('helper.c')
current = original = helper.read_text()
if timer:
    original = current.replace(insertions[recalc].replace(level_poll, old_poll), recalc, 1)
for old, new in insertions.items():
    original = original.replace(new, old, 1)
if winpe and original != current:
    # Accepter aussi l'édition WinPE antérieure complète. Vérifier la
    # somme de l'amont et la reconstruction exacte avant toute écriture.
    for old, new in previous_nt.items():
        original = original.replace(new, old, 1)
if hashlib.sha256(original.encode()).hexdigest() != '32a143847f3ced51dbe88533910b3fcddbcbd5919a5a28e26a323d30e4f339c0':
    raise ValueError('helper.c Unicorn inconnu')
patched = original
for old, new in insertions.items():
    if patched.count(old) != 1:
        raise ValueError('point de modification Unicorn inconnu')
    patched = patched.replace(old, new)
prior_nt = original
if winpe:
    for old, new in previous_nt.items():
        prior_nt = prior_nt.replace(old, new)
legacy_timer = timer and not winpe and current == patched.replace(level_poll, old_poll)
if current == original or (winpe and current == prior_nt) or legacy_timer:
    helper.write_text(patched)
elif current != patched:
    raise ValueError('modification Unicorn partielle')
