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
 * Aucune donnée de pile n’est utilisée avant la validation définitive. */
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
    mov x14, #0
    add x13, x13, #16
    b .Lprepare
    .space 1532-256-(.-ObTimerStart)
.Lprepare:
    mov x17, x14
.Latomic:
    .arch_extension lse
    casal x17, x13, [x16]
    cmp x17, x14
    b.ne 9f
    sub x13, x13, #16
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

/* +144 vaut 0 (libre), 16 + propriétaire (révocable), puis propriétaire
 * (irrévocable). Le CPU 3 ne remplace qu’une réservation continue de
 * trois secondes. Aucun état ne revient à une valeur antérieure. */
.Lwatch_claim:
    ldr x13, [x0, #232]
    cmp x13, #3
    b.ne 9f
    cmp x16, #17
    b.lo 9f
    cmp x16, #19
    b.hi 9f
    mrs x17, cntpct_el0
    ldr x14, [x0, #3088]
    cmp x14, x16
    b.eq .Lage
    str x16, [x0, #3088]
    str x17, [x0, #3096]
    b 9f
.Lage:
    ldr x13, [x0, #3096]
    sub x17, x17, x13
    mrs x13, cntfrq_el0
    add x13, x13, x13, lsl #1
    cmp x17, x13
    b.lo 9f
    add x16, x15, #144
    mov x13, #20
    b .Lprepare

/* Le CPU 4 tente une lecture non bloquante sous le verrou de la commande.
 * Un refus ne retarde ni le réarmement du minuteur ni le calcul. */
.Lreader:
    ldr x13, [x0, #3144]
    cbnz x13, 9f
    add x16, x0, #3104
    ldar x13, [x16]
    cbz x13, .Ltry_read
    ldr x14, [x0, #3128]
    add x14, x14, #1
    str x14, [x0, #3128]
    b 9f
.Ltry_read:
    mov x14, #5
    casal x13, x14, [x16]
    cbnz x13, 9f
    ldp x13, x14, [x16, #8]
    stp x13, x14, [x16, #32]
    stlr xzr, [x16]
    b 9f
