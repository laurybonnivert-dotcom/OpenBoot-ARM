/* Page réservée du primaire, code autonome sans pile. X9–X17 sont réservés
 * au vecteur. Un lot est lancé à chaque nouvelle interruption de CNTP. */
    .space 1024-256-(.-ObTimerStart)
.Lcommand:
    mov x1, #0
    mov x2, #0
    mov x3, #0
    mov x6, #0
    add x18, x0, #144
    add x19, x0, #136
    add x20, x0, #3072
    ldr x21, [x0, #240]
.Lwait_tick:
    ldar x5, [x18]
    cbnz x5, .Lleave
    cmp x3, x21
    b.hs .Lwait_tick
    ldr x5, [x0, #176]
    cmp x5, x6
    b.eq .Lwait_tick
    mov x6, x5
    mov x4, #32768
.Lhalf:
    add x2, x2, #1
    add x1, x1, x2
    subs x4, x4, #1
    b.ne .Lhalf
    str x1, [x0, #128]             // Résultat provisoire, jamais consommé.
    mov x4, #32768
.Lfinish:
    add x2, x2, #1
    add x1, x1, x2
    subs x4, x4, #1
    b.ne .Lfinish
    ldar x5, [x18]
    cbnz x5, .Lleave
    add x3, x3, #1
    and x5, x3, #1
    str x1, [x20, x5, lsl #3]
    stlr x3, [x19]
    b .Lwait_tick
.Lleave:
    br x8

/* Seul le CPU 2 publie la décision. Le CPU 1 reste prioritaire s’il
 * a lui-même détecté la panne. La valeur publiée est le numéro CPU + 1. */
.Lelect:
    add x13, x0, #232
    ldar x13, [x13]
    cmp x13, #2
    b.ne 9f
    ldr x15, [x0, #168]
    cbz x15, 9f
    add x16, x15, #144
    ldar x13, [x16]
    cbnz x13, 9f
    ldr x14, [x15, #240]
    cbz x14, 9f
    add x13, x15, #136
    ldar x13, [x13]
    cmp x13, x14
    b.eq .Lnormal
    ldr x14, [x0, #240]
    cbz x14, 9f
    // Le CPU 1 ne peut reprendre la pile que depuis son interruption.
    // Son calcul peut continuer alors que son minuteur est muet.
    add x13, x14, #176
    ldar x13, [x13]
    ldr x17, [x0, #3072]
    cmp x13, x17
    b.ne .Lseen
    ldr x17, [x0, #3080]
    cbnz x17, .Lcheck
.Lseen:
    str x13, [x0, #3072]
    mrs x17, cntpct_el0
    str x17, [x0, #3080]
.Lcheck:
    ldr x17, [x0, #216]
    cbz x17, 9f
    ldr x17, [x0, #3080]
    cbz x17, 9f
    mrs x13, cntpct_el0
    sub x13, x13, x17
    mrs x17, cntfrq_el0
    cmp x13, x17, lsl #1
    b.hs .Ldouble
    ldr x13, [x14, #216]
    cbz x13, 9f
    mov x13, #2
    stlr x13, [x16]
    b 9f
.Lnormal:
    stlr x11, [x16]
    b 9f
.Ldouble:
    ldr x13, [x14, #176]
    ldr x17, [x0, #3072]
    cmp x13, x17
    b.ne 9f
    mov x7, #3
    stlr x7, [x16]
    b .Lrestore
.Ldecided:
    cmp x16, #2
    b.ne 9f
    ldr x13, [x0, #232]
    cmp x13, #1
    b.ne 9f
    mov x7, #2
.Lrestore:
    mov x0, x15
    add x8, x0, #512
    msr elr_el1, x8
    mov x13, #0x3c5
    msr spsr_el1, x13
    eret
