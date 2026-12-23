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

/* Chaque candidat décide depuis sa propre interruption, après EOIR.
 * Le primaire peut terminer même si tous les remplaçants sont absents.
 * Les secondaires attendent respectivement 2, 3 et 4 secondes sans lot.
 * Aucune donnée de pile n’est utilisée avant la réservation définitive. */
.Lelect:
    ldr x15, [x0, #168]
    cbnz x15, .Lbackup
    ldr x13, [x0, #152]
    cbz x13, 9f
    mov x15, x0
    ldr x14, [x0, #240]
    ldr x16, [x0, #136]
    cmp x16, x14
    b.ne 9f
    mov x13, #1
    b .Lclaim
.Lbackup:
    add x13, x0, #232
    ldar x13, [x13]
    cbz x13, 9f
    ldr x14, [x0, #216]
    cbz x14, 9f
    add x13, x13, #1
    mrs x14, cntfrq_el0
    mul x14, x14, x13
    ldr x16, [x0, #208]
    mrs x17, cntpct_el0
    sub x17, x17, x16
    cmp x17, x14
    b.lo 9f
    // Revalider le dernier lot même si une ancienne alerte est mémorisée.
    add x16, x15, #136
    ldar x16, [x16]
    ldr x14, [x0, #200]
    cmp x16, x14
    b.ne 9f
.Lclaim:
    add x16, x15, #144
    mov x17, #0
    b .Latomic
    .space 1536-256-(.-ObTimerStart)
.Latomic:
    .arch_extension lse
    casal x17, x13, [x16]
    cbnz x17, 9f
    cmp x13, #1
    b.eq 9f                         // CPU 0 retrouve .Lleave après ERET.
    mov x7, x13
.Lrestore:
    mov x0, x15
    add x8, x0, #512
    msr elr_el1, x8
    mov x13, #0x3c5
    msr spsr_el1, x13
    eret
