"""Activer le vecteur EL2 pour les abandons de données EL1 dans une copie d'Unicorn."""
import hashlib
from pathlib import Path
import sys

source = Path(sys.argv[1])/'src/qemu/accel/tcg/cpu-exec.c'
original = '03650a375bcc0dbe3d525dc2e276e4051b2f66fcf818af34cae0b45f3b1c1867'
marker = '        // Unicorn: call registered interrupt callbacks'
route = '''#if defined(TARGET_AARCH64)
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
text = source.read_text()
base = text.replace(route, '')
if hashlib.sha256(base.encode()).hexdigest() != original or base.count(marker) != 1:
    raise ValueError('boucle Unicorn inconnue')
patched = base.replace(marker, route+marker)
if text == base:
    source.write_text(patched)
elif text != patched:
    raise ValueError('modification Unicorn inattendue')
