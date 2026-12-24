/* Secondaires EL1h. X0..5 appartiennent au calcul. Chaque PPI lit la
 * phase publiée par le banc à +184 dans la page du primaire. */
    add x9, x0, #0x800
    msr vbar_el1, x9
    isb
    ldr x19, [x0, #192]             // UID ACPI
    movz x10, #0x51, lsl #32
    movk x10, #1, lsl #16
    add x20, x10, x19, lsl #17     // SGI_base locale
    movk x10, #23, lsl #16          // SGI_base de l’UID 11
    mov w9, #0x8000
    str w9, [x20, #0x410]
    mov w9, #0xa0
    str w9, [x20, #0x180]
    mov w9, #0x20000
    str w9, [x20, #0x100]
    dsb sy
    mov x9, #255
    msr ICC_PMR_EL1, x9
    mov x11, #1
    msr ICC_IGRPEN1_EL1, x11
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
    mrs x13, ICC_IAR1_EL1
    cmp x13, #17
    b.eq .Ltick
    cmp x13, #5
    b.eq .Lsgi
    cmp x13, #7
    b.ne .Lerror
.Lsgi:
    mrs x14, ICC_RPR_EL1
    cmp x13, #5
    mov x15, #0x40
    mov x16, #0x60
    csel x15, x15, x16, eq
    cmp x14, x15
    b.ne .Lerror
    msr ICC_EOIR1_EL1, x13
    add x15, x0, #188
    add x15, x15, x13, lsl #2     // +208 pour 5, +216 pour 7
    ldr x14, [x15]
    add x14, x14, #1
    stlr x14, [x15]
    eret
.Lerror:
    str x11, [x0, #248]
    msr ICC_EOIR1_EL1, x13
    eret

.Ltick:
    msr ICC_EOIR1_EL1, x13
    ldr x14, [x0, #176]
    add x14, x14, #1
    str x14, [x0, #176]
    cmp x19, #11
    b.ne .Lphase
    ldr w14, [x20, #0x200]
    str x14, [x0, #224]            // observation par la cible elle-même
.Lphase:
    ldr x15, [x0, #168]
    add x15, x15, #184
    ldar x16, [x15]
    ldr x17, [x0, #200]
    cmp x16, x17
    b.eq .Lrearm
    cmp x19, #3
    b.eq .Lremote
    b.hi .Lrearm
    tbz x16, #0, .Lrecord
    cmp x19, #1
    mov x14, #8
    movk x14, #0x502, lsl #16
    b.eq .Lsend
    movk x14, #0x702, lsl #16
.Lsend:
    movk x14, #1, lsl #32
    dsb ishst
    msr ICC_SGI1R_EL1, x14
    isb
    b .Lrecord
.Lremote:
    tbnz x16, #0, .Lrecord
    tbz x16, #1, .Ldisable
    mov w14, #0x4700
    movk w14, #0x6700, lsl #16
    str w14, [x10, #0x404]
    ldr w14, [x10, #0x404]
    str x14, [x0, #224]
    mov w14, #0xa0
    str w14, [x10, #0x100]
    dsb sy
    ldr w15, [x10, #0x180]
    str x15, [x0, #240]
    b .Lrecord
.Ldisable:
    mov w14, #0x20000
    movk w14, #0xa0
    str w14, [x10, #0x180]         // le PPI distant doit rester armé
    dsb sy
    ldr w15, [x10, #0x100]
    str x15, [x0, #232]
.Lrecord:
    add x15, x0, #200
    stlr x16, [x15]
.Lrearm:
    msr cntp_tval_el0, x12
    msr cntp_ctl_el0, x11
    isb
    eret
