/* x8 pointe vers la trame RD, x9 contient les priorités, x10 le nombre attendu. */
.text
    adr x0, vectors
    msr vbar_el1, x0
    isb
    mov x2, #1
    msr ICC_IGRPEN1_EL1, x2
    mov x2, #0xff
    msr ICC_PMR_EL1, x2
    isb
    str wzr, [x8, #0x14]
    ldr w12, [x8, #0x14]
    add x8, x8, #0x10, lsl #12
    mov w2, #0xb0
    str w2, [x8, #0x80]
    /* Créer une demande masquée, l'activer puis l'annuler avant l'IRQ. */
    mov w3, #16
    str w3, [x8, #0x200]
    ldr w18, [x8, #0x280]
    str w3, [x8, #0x100]
    ldr w19, [x8, #0x200]
    str w3, [x8, #0x280]
    ldr w20, [x8, #0x200]
    str w3, [x8, #0x180]
    mov x21, #0
    mov x27, #0
    mov w2, #0xa0
    str w9, [x8, #0x404]
    ldr w13, [x8, #0x404]
    str w2, [x8, #0x100]
    mov w3, #0x20
    str w3, [x8, #0x180]
    ldr w14, [x8, #0x100]
    str w3, [x8, #0x100]
    ldr w15, [x8, #0x180]
    mov x5, #0
    mov x6, #0
    mov x7, #0
    dsb sy
    b ready
.org 0xc0
ready:
    msr daifclr, #2
    isb
1:  cmp x5, x10
    b.lo 1b
    msr daifset, #2
    isb
    mrs x16, ICC_IAR1_EL1
    mrs x17, ICC_RPR_EL1
    ldr w22, [x8, #0x300]
    ldr w23, [x8, #0x200]
    b done
.org 0x100
done:
    b done
.org 0x800
vectors:
    .space 0x280
    mrs x4, ICC_IAR1_EL1
    mrs x11, ICC_RPR_EL1
    ldr w24, [x8, #0x300]
    /* Redemander la SGI active puis annuler seulement la seconde demande. */
    str w24, [x8, #0x200]
    ldr w25, [x8, #0x200]
    and w25, w25, w24
    orr w27, w27, w25
    str w24, [x8, #0x280]
    ldr w26, [x8, #0x300]
    orr x21, x21, x26
    orr x6, x4, x6, lsl #8
    orr x7, x11, x7, lsl #8
    msr ICC_EOIR1_EL1, x4
    add x5, x5, #1
    eret
