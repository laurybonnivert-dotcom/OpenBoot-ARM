/* Seul le primaire demande le changement. Les onze autres restent
 * en EL1 dans une boucle de lecture, IRQ et FIQ masquées dans DAIF. */
.text
    mov x20, x0
    mov x21, x1
    mov x22, x2
    mov x23, x3
    cbnz x2, secondary
primary:
    stlr x21, [x20]
#ifndef OB_SPIN
    add x4, x20, #128
    mov x5, #11
1:  ldar x6, [x4]
    cmp x6, x21
    b.ne 1b
    add x4, x4, #128
    subs x5, x5, #1
    b.ne 1b
#endif
    cmp x21, x23
    b.eq done
    movz w0, #0x4f42
    movk w0, #0xc600, lsl #16
    smc #0
    cbnz x0, error
    add x21, x21, #1
    b primary

secondary:
#ifdef OB_SPIN
    /* Aucun acquittement invité, même entre deux changements consécutifs. */
2:  ldar x6, [x20]
    cmp x6, x23
    b.ne 2b
    b done
#else
    add x4, x20, x22, lsl #7
2:  ldar x6, [x20]
    cmp x6, x21
    b.ne 2b
    stlr x21, [x4]
    cmp x21, x23
    b.eq done
    add x21, x21, #1
    b 2b
#endif
error:
    b error
.org 0x100
done:
    b done
