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
    ret
ObLoadEnd:

#ifdef OB_TIMER_LOAD
/* Section copiée à page+256. X0 reste la base de la page pendant le calcul.
 * X9 à X17 sont réservés au minuteur, sans pile et sans appel externe. */
.globl ObTimerStart
.globl ObTimerEnd
ObTimerStart:
    add x9, x0, #0x800
    msr vbar_el1, x9
    isb
    movz x10, #0xf, lsl #32
    movk x10, #0x3000, lsl #16
    mov w9, #255
    str w9, [x10, #4]
    mov w11, #1
    str w11, [x10]
    mrs x12, cntfrq_el0
    mov x13, #50
    udiv x12, x12, x13
    msr cntp_tval_el0, x12
    msr cntp_ctl_el0, x11
    msr daifclr, #2
    isb
    add x9, x0, #32
    br x9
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
    // Surveillance locale du primaire. N'écrire que dans notre propre page.
    ldr x15, [x0, #168]
    cbz x15, 7f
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
#endif
    msr cntp_tval_el0, x12
    msr cntp_ctl_el0, x11
    isb
    eret
ObTimerEnd:
#endif
