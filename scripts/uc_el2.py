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
# Éviter qu'une boucle liée par tb_add_jump ne contourne le contrôle CNTP.
previous = poll.replace('        *last_tb = NULL;\n', '')
text = source.read_text()
base = text.replace(poll+loop, loop).replace(previous+loop, loop)
base = base.replace(route, '').replace(legacy, '')
if hashlib.sha256(base.encode()).hexdigest() != original or base.count(marker) != 1:
    raise ValueError('boucle Unicorn inconnue')
patched = base.replace(marker, route+marker).replace(loop, poll+loop)
prior = patched.replace(poll+loop, previous+loop)
if text == patched:
    pass
elif text in (base, base.replace(marker, legacy+marker), prior):
    source.write_text(patched)
else:
    raise ValueError('modification Unicorn inattendue')
