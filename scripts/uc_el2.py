"""Activer le vecteur EL2 pour les abandons de données et SMC #0 EL1 dans une copie d'Unicorn."""
import hashlib
from pathlib import Path
import sys

source = Path(sys.argv[1])/'src/qemu/accel/tcg/cpu-exec.c'
original = '03650a375bcc0dbe3d525dc2e276e4051b2f66fcf818af34cae0b45f3b1c1867'
marker = '        // Unicorn: call registered interrupt callbacks'
legacy = '''#if defined(TARGET_AARCH64)
        if (cpu->exception_index == EXCP_DATA_ABORT) {
            CPUArchState *env = cpu->env_ptr;
            if (env->exception.target_el == 2 && arm_current_el(env) == 1 &&
                env->cp15.vbar_el[2] && (env->cp15.hcr_el2 & HCR_VM)) {
                CPU_GET_CLASS(cpu)->do_interrupt(cpu);
                cpu->exception_index = -1;
                *ret = EXCP_INTERRUPT;
                return false;
            }
        }
#endif
'''
# pre_smc a déjà donné la cible et le syndrome. Garder les autres traps
# (notamment les MRS) sur le trajet normal d'Unicorn.
route = legacy.replace('== EXCP_DATA_ABORT)', '''== EXCP_DATA_ABORT ||
            cpu->exception_index == EXCP_HYP_TRAP)''').replace(
    'if (env->exception.target_el', '''bool smc0 = env->exception.syndrome == 0x5e000000 &&
                        (env->cp15.hcr_el2 & HCR_TSC);
            if ((cpu->exception_index == EXCP_DATA_ABORT || smc0) &&
                env->exception.target_el''')
poll = ''
loop = '    if (unlikely(cpu->interrupt_request)) {'
ipi = Path(sys.argv[1]).name in ('uc-ipi', 'uc-sgi', 'uc-multi', 'uc-winpe')
if ipi or Path(sys.argv[1]).name == 'uc-timer':
    poll = '''#if defined(TARGET_AARCH64)
    CPUArchState *ob_env = cpu->env_ptr;
    if (ob_env->ob_ticks && arm_current_el(ob_env) == 1) {
        extern void ob_poll_timer(CPUArchState *);
        *last_tb = NULL;
        ob_poll_timer(ob_env);
    }
#endif
'''
if ipi:
    route = route.replace('== EXCP_HYP_TRAP)', '== EXCP_HYP_TRAP || cpu->exception_index == EXCP_UDEF)')
    route = route.replace('|| smc0)', '''|| smc0 ||
                 (cpu->exception_index == EXCP_UDEF && (env->exception.syndrome >> 26) == 0x18))''')
    poll = poll.replace('if (ob_env->ob_ticks &&', 'if ((ob_env->ob_ticks || ob_env->ob_receiver) &&')
    poll = poll.replace('        ob_poll_timer(ob_env);', '''        extern void ob_poll_ipi(CPUArchState *);
        if (ob_env->ob_receiver)
            ob_poll_ipi(ob_env);
        if (ob_env->ob_ticks)
            ob_poll_timer(ob_env);''')
if Path(sys.argv[1]).name == 'uc-winpe':
    # QEMU choisit le niveau cible et prépare syndrome et adresse de faute.
    # Laisser le vecteur invité décider de la suite, y compris d'un renvoi.
    route = route.replace('#if defined(TARGET_AARCH64)', '''#if defined(TARGET_AARCH64)
        if (cpu->exception_index == EXCP_DATA_ABORT ||
            cpu->exception_index == EXCP_PREFETCH_ABORT ||
            cpu->exception_index == EXCP_BKPT || cpu->exception_index == EXCP_SWI ||
            cpu->exception_index == EXCP_UDEF) {
            CPUArchState *env = cpu->env_ptr;
            if (env->exception.target_el == 1 && arm_current_el(env) <= 1 &&
                is_a64(env) && env->cp15.vbar_el[1] && (env->cp15.hcr_el2 & HCR_VM)) {
                CPU_GET_CLASS(cpu)->do_interrupt(cpu);
                cpu->exception_index = -1;
                *ret = EXCP_INTERRUPT;
                return false;
            }
        }''')
# WinPE uniquement. Renvoyer le piège WFI de l'invité à m1n1. Ne pas
# intercepter WFE, utilisé pour la synchronisation entre processeurs.
prior_route, prior_poll = route, poll
winpe = Path(sys.argv[1]).name == 'uc-winpe'
if winpe:
    route = route.replace('|| smc0 ||', '''|| smc0 ||
                 (cpu->exception_index == EXCP_UDEF && env->exception.syndrome == 0x07e00000 &&
                  (env->cp15.hcr_el2 & HCR_TWI)) ||''')
    poll = poll.replace('arm_current_el(ob_env) == 1', 'arm_current_el(ob_env) <= 1')

# Une seule tranche par fil. Les deux moteurs sont appelés successivement.
# Arrêter entre deux blocs, avant le traitement de l’interruption suivante.
slice_header = """#if defined(TARGET_AARCH64)
#include <time.h>
static __thread struct uc_struct *ob_owner;
static __thread uint64_t ob_until;
static __thread unsigned ob_blocks;

static uint64_t ob_time_us(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

UNICORN_EXPORT
void uc_ob_slice(struct uc_struct *uc, unsigned us)
{
    ob_owner = us ? uc : NULL;
    ob_until = ob_time_us() + us;
    ob_blocks = 0;
}
#endif
"""
slice_poll = """    if (ob_env->ob_receiver && ob_owner == cpu->uc) {
        *last_tb = NULL;
        if (!(++ob_blocks & 255) && ob_time_us() >= ob_until) {
            cpu->uc->stop_request = true;
            cpu->exception_index = EXCP_INTERRUPT;
            return true;
        }
    }
"""

# Éviter qu'une boucle liée par tb_add_jump ne contourne le contrôle CNTP.
previous = poll.replace('        *last_tb = NULL;\n', '')
text = source.read_text()
current_cpu = text
if winpe:
    text = text.replace(slice_header, '').replace(slice_poll, '')
base = text.replace(poll+loop, loop).replace(previous+loop, loop)
if winpe:
    base = base.replace(prior_poll+loop, loop).replace(prior_route, '')
base = base.replace(route, '').replace(legacy, '')
if hashlib.sha256(base.encode()).hexdigest() != original or base.count(marker) != 1:
    raise ValueError('boucle Unicorn inconnue')
patched = base.replace(marker, route+marker).replace(loop, poll+loop)
prior = patched.replace(poll+loop, previous+loop)
old_nt = base.replace(marker, prior_route+marker).replace(loop, prior_poll+loop)
if not ((winpe and text == old_nt) or text in (patched, base, base.replace(marker, legacy+marker), prior)):
    raise ValueError('modification Unicorn inattendue')
if winpe:
    header = 'static inline bool cpu_handle_interrupt(CPUState *cpu,'
    point = '    CPUArchState *ob_env = cpu->env_ptr;\n'
    if patched.count(header) != 1 or patched.count(point) != 1:
        raise ValueError('boucle de répartition inconnue')
    patched = patched.replace(header, slice_header+header).replace(point, point+slice_poll)
if current_cpu not in (text, patched):
    raise ValueError('tranche Unicorn inconnue')
if current_cpu != patched:
    source.write_text(patched)

if winpe:
    # Le WFI de m1n1 à EL2 doit lui aussi observer le minuteur. La boucle
    # de traduction ne le consulte normalement qu'entre deux blocs invités.
    helper = source.parents[2]/'target/arm/op_helper.c'
    before = '    cs->exception_index = EXCP_HLT;'
    prior_wait = """    if (arm_current_el(env) == 2 && is_a64(env) && env->ob_ticks &&
        (env->cp15.hcr_el2 & (HCR_VM | HCR_TWI)) == (HCR_VM | HCR_TWI) &&
        env->cp15.esr_el[2] == 0x07e00000) {
        extern void ob_poll_timer(CPUARMState *);
        for (unsigned i = 0; i < 2000 && !cs->exit_request; ++i) {
            ob_poll_timer(env);
            if (cs->interrupt_request & CPU_INTERRUPT_FIQ)
                return;
            usleep(100);
        }
    }
"""
    # Les pauses de la console vont jusqu’à 3,5 s. Conserver la vérification
    # de la FIQ et de la demande d’arrêt à chaque tour, sans avancer le PC.
    wait = prior_wait.replace('i < 2000', 'i < 40000')
    # Un WFI du premier moteur ne doit jamais retenir le fil du second.
    # Le traducteur A64 a déjà placé PC après WFI. Réessayer au même
    # endroit tant qu’aucune source réelle du modèle ne provoque le réveil.
    solo = wait
    wait = solo.replace('        for (unsigned i = 0;', """        if (env->ob_receiver) {
            extern void ob_poll_ipi(CPUARMState *);
            ob_poll_ipi(env);
            ob_poll_timer(env);
            if (cs->interrupt_request & (CPU_INTERRUPT_FIQ | CPU_INTERRUPT_HARD))
                return;
            env->pc -= insn_len;
            cs->uc->stop_request = true;
            cs->exception_index = EXCP_INTERRUPT;
            cpu_loop_exit(cs);
        }
        for (unsigned i = 0;""")
    current = helper.read_text()
    raw = current.replace(wait+before, before).replace(solo+before, before).replace(prior_wait+before, before)
    if (hashlib.sha256(raw.encode()).hexdigest() !=
            '7034de6c7f50181b33604e91dbbb42b07a5de3169c70bc585c3250a34dc3219c'
            or raw.count(before) != 1):
        raise ValueError('op_helper.c Unicorn inconnu')
    if current in (raw, raw.replace(before, prior_wait+before), raw.replace(before, solo+before)):
        helper.write_text(raw.replace(before, wait+before))
    elif current != raw.replace(before, wait+before):
        raise ValueError('attente WFI inattendue')
