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
text = source.read_text()
base = text.removesuffix(extension)
if hashlib.sha256(base.encode()).hexdigest() != digest:
    raise ValueError('interface ARM64 Unicorn inconnue')
if text == base:
    source.write_text(base+extension)


def replace(name, digest, marker, replacement):
    """N'étendre que les deux fichiers connus, sans empiler les ajouts."""
    file = source.with_name(name)
    current = file.read_text()
    original = current.replace(replacement, marker, 1)
    if original.count(marker) != 1 or hashlib.sha256(original.encode()).hexdigest() != digest:
        raise ValueError(f'Unicorn ARM64 inattendu dans {name}')
    if original == current:
        file.write_text(original.replace(marker, replacement))


# Ce profil utilise l'interface logicielle de m1n1. Les registres ICH sont
# propres au CPU et ne pilotent jamais directement VI, qui dépend de HCR_EL2.
line = '    uint32_t irq_line_state;'
replace('cpu.h', '06adbe85ff2f82ccb81043c7b4c02ace765fa7b02b155114610532bc7b67508e',
        line, '    uint64_t ob_lr[8], ob_vmcr, ob_ich_hcr;\n'+line)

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
replace('helper.c', '32a143847f3ced51dbe88533910b3fcddbcbd5919a5a28e26a323d30e4f339c0',
        marker, registers)
