/* Inclus dans la page privée EL1 de la sonde J614s.
 * Décision en +144. Le CPU 0 et ses remplaçants doivent passer ici
 * avant de toucher de nouveau à la pile ou au code déchargeable de Mu. */
    .arch_extension fp
    .space 512-256-(.-ObTimerStart)
    msr daifset, #15
    msr cntp_ctl_el0, xzr
    isb
    add x9, x0, #144
    ldar x9, [x9]
#ifdef OB_COMMAND
    add x13, x7, #16
    cmp x9, x13
    b.ne .Lrevoked
#else
    cmp x9, x7
    b.ne .Lpark_old
#endif
    add x9, x0, #3520
    ldp x10, x11, [x9, #112]
    msr mair_el1, x10
    msr tcr_el1, x11
    ldp x10, x11, [x9, #128]
    msr ttbr0_el1, x10
    msr ttbr1_el1, x11
    ldp x10, x11, [x9, #144]
    msr vbar_el1, x10
    msr cpacr_el1, x11
    ldp x10, x11, [x9, #160]
    msr tpidr_el1, x10
    isb
    tlbi vmalle1
    dsb ish
    isb
    msr sctlr_el1, x11
    isb
    ldp x18, x19, [x9]
    ldp x20, x21, [x9, #16]
    ldp x22, x23, [x9, #32]
    ldp x24, x25, [x9, #48]
    ldp x26, x27, [x9, #64]
    ldp x28, x29, [x9, #80]
    ldp x30, x10, [x9, #96]
    mov sp, x10
    ldp d8, d9, [x9, #192]
    ldp d10, d11, [x9, #208]
    ldp d12, d13, [x9, #224]
    ldp d14, d15, [x9, #240]
    ldr x10, [x9, #176]
#ifdef OB_COMMAND
    // SP est rétabli mais n’a jamais été déréférencé. Les interruptions
    // restent masquées. La révocation et la validation ont la même cible.
    .arch_extension lse
    add x16, x0, #144
    mov x17, x13
    casal x17, x7, [x16]
    cmp x17, x13
    b.ne .Lrevoked
#endif
    mov x0, x7
    // Restaurer la cadence de Mu (100 Hz) avec une nouvelle échéance.
    mrs x11, cntfrq_el0
    mov x12, #100
    udiv x11, x11, x12
    msr cntp_tval_el0, x11
    mov x11, #1
    msr cntp_ctl_el0, x11
    isb
    msr daif, x10
    ret
#ifdef OB_COMMAND
.Lrevoked:
    cmp x7, #1
    b.ne .Lpark_wait
#endif
.Lpark_old:
    mov x9, #1
    str x9, [x0, #248]
.Lpark_wait:
    wfe
    b .Lpark_wait

/* Point de retour ABI AArch64. Le primaire ne réutilise plus sa pile
 * après publication. Ses interruptions ont leur propre vecteur sans pile. */
    .globl ObCheckpoint
ObCheckpoint:
    mrs x10, daif
    msr daifset, #15
    add x9, x0, #3520
    str x10, [x9, #176]
    stp x18, x19, [x9]
    stp x20, x21, [x9, #16]
    stp x22, x23, [x9, #32]
    stp x24, x25, [x9, #48]
    stp x26, x27, [x9, #64]
    stp x28, x29, [x9, #80]
    mov x10, sp
    stp x30, x10, [x9, #96]
    mrs x10, mair_el1
    mrs x11, tcr_el1
    stp x10, x11, [x9, #112]
    mrs x10, ttbr0_el1
    mrs x11, ttbr1_el1
    stp x10, x11, [x9, #128]
    mrs x10, vbar_el1
    mrs x11, cpacr_el1
    stp x10, x11, [x9, #144]
    mrs x10, tpidr_el1
    mrs x11, sctlr_el1
    stp x10, x11, [x9, #160]
    stp d8, d9, [x9, #192]
    stp d10, d11, [x9, #208]
    stp d12, d13, [x9, #224]
    stp d14, d15, [x9, #240]
    dmb ish
    mov x7, #1
    add x8, x0, #512
    add x9, x0, #256
    br x9
