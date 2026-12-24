/* Routine sans pile ni relogement. X0 désigne une page privée du banc Mu. */
.text
.p2align 2
.globl ObLoad
.globl ObLoadEnd
ObLoad:
    mov x1, x0
    mov x2, #0
    mov x3, #0
1:
    mov x4, #4096
2:
    add x2, x2, #1
    add x1, x1, x2
    str x1, [x0, #128]
    ldr x1, [x0, #128]
    subs x4, x4, #1
    b.ne 2b
    add x3, x3, #1
    dmb ish
    str x3, [x0, #136]
    ldr x5, [x0, #144]
    cbz x5, 1b
    dmb ish
    str x2, [x0, #160]
    ldr x5, [x0, #152]
    cbnz x5, 3f
#ifdef OB_TIMER_LOAD
    msr daifset, #2
    msr cntp_ctl_el0, xzr
#endif
    add x5, x0, #8
    br x5
3:
#ifdef OB_FAILOVER
    br x8
#else
    ret
#endif
ObLoadEnd:

#ifdef OB_TIMER_LOAD
/* Section copiée à page+256. X0 reste la base de la page pendant le calcul.
 * X9 à X17 sont réservés au minuteur, sans pile et sans appel externe. */
.globl ObTimerStart
.globl ObTimerEnd
ObTimerStart:
#ifdef OB_SMP_GIC
#include "mu_gic_load.S"
#else
    add x9, x0, #0x800
    msr vbar_el1, x9
    isb
    movz x10, #0xf, lsl #32
    movk x10, #0x3000, lsl #16
#ifdef OB_FAILOVER
    // Mu a déjà configuré cette banque sur le primaire.
    mov w11, #1
    ldr x9, [x0, #152]
    cbnz x9, 6f
#endif
    mov w9, #255
    str w9, [x10, #4]
    mov w11, #1
    str w11, [x10]
6:
    mrs x12, cntfrq_el0
    mov x13, #50
    udiv x12, x12, x13
    msr cntp_tval_el0, x12
    msr cntp_ctl_el0, x11
    msr daifclr, #2
    isb
#ifdef OB_COMMAND
    ldr x9, [x0, #152]
    cbnz x9, .Lcommand
#endif
    add x9, x0, #32
    br x9
#ifdef OB_FAILOVER
#include "mu_resume.S"
#endif
#ifdef OB_COMMAND
#include "mu_command.S"
#endif
    .space 0xa80-256-(.-ObTimerStart)
    ldr w13, [x10, #12]
    str w13, [x10, #16]
    ldr x14, [x0, #176]
    add x14, x14, #1
    str x14, [x0, #176]
#ifdef OB_TIMER_WATCH
    // Panne du gestionnaire après EOIR. CNTP reste masqué par m1n1.
    ldr x13, [x0, #184]
    cbz x13, 4f
    str x14, [x0, #192]
    eret
4:
    // Chaque secondaire conserve le diagnostic dans sa propre page.
    ldr x15, [x0, #168]
    cbz x15, 7f
#ifdef OB_FAILOVER
    // Le compteur de calcul cesse volontairement au retour dans Mu.
#ifdef OB_COMMAND
    add x16, x0, #232
    ldar x16, [x16]
    cmp x16, #4
    b.eq .Lreader
#endif
    add x16, x15, #144
    ldar x16, [x16]
#ifdef OB_COMMAND
    tbnz x16, #4, .Lwatch_claim
#endif
    cbnz x16, 9f
#endif
    add x15, x15, #136
    ldar x16, [x15]
    cbz x16, 7f
    mrs x17, cntpct_el0
    ldr x13, [x0, #200]
    cmp x16, x13
    b.eq 5f
    str x16, [x0, #200]
    str x17, [x0, #208]
    ldr x13, [x0, #216]
    cbz x13, 7f
    ldr x13, [x0, #224]
    cbnz x13, 7f
    str x16, [x0, #224]
    b 7f
5:
    ldr x13, [x0, #216]
    cbnz x13, 7f
    ldr x13, [x0, #208]
    sub x17, x17, x13
    mrs x13, cntfrq_el0
    cmp x17, x13, lsl #1
    b.lo 7f
    ldar x13, [x15]
    cmp x13, x16
    b.ne 7f
    str x17, [x0, #216]
7:
#ifdef OB_COMMAND
    b .Lelect
9:
#elif defined(OB_FAILOVER)
    // L’arbitre désigné publie une seule décision, après son EOIR.
    ldr x13, [x0, #232]
    cbz x13, 9f
    ldr x15, [x0, #168]
    cbz x15, 9f
    add x16, x15, #144
    ldar x13, [x16]
    cbnz x13, 9f
    ldr x13, [x0, #216]
    cbnz x13, 8f
    ldr x13, [x15, #240]
    cbz x13, 9f
    stlr x11, [x16]                 // 1, fin normale du CPU 0
    b 9f
8:
    mov x7, #2
    stlr x7, [x16]                  // 2, seul le CPU 1 peut revenir
    mov x0, x15
    add x8, x0, #512
    msr elr_el1, x8
    mov x13, #0x3c5
    msr spsr_el1, x13
    eret
9:
#endif
#endif
    msr cntp_tval_el0, x12
    msr cntp_ctl_el0, x11
    isb
    eret
#endif
ObTimerEnd:
#endif
