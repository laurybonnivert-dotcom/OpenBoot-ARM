/* Invité EL1h minimal. Chaque secondaire possède un minuteur et un GICC. */
.text
    adr x0, vectors
    msr vbar_el1, x0
    isb
#ifdef OB_GIC42
    movz x1, #0x54, lsl #32
    nop
#else
    movz x1, #0xf, lsl #32
    movk x1, #0x3000, lsl #16
#endif
    str w6, [x1, #4]
    mov w2, #1
    str w2, [x1]
    mov x5, #0
    msr cntp_cval_el0, xzr
    msr cntp_ctl_el0, x2
#ifdef OB_DIST
    /* Le PPI a expiré pendant le masquage. Seul ISENABLER le libère. */
#ifdef OB_GIC42
    movz x8, #0x50, lsl #32
#else
    movz x8, #0xf, lsl #32
#endif
    ldr w10, [x8, #0x180]
    mov w9, #0x8000
    str w9, [x8, #0x410]
    mov w9, #0x20000
    str w9, [x8, #0x100]
    ldr w11, [x8, #0x180]
#endif
    msr daifclr, #2
    isb
1:  cbz x5, 1b
    ldr w7, [x1, #4]
done:
    nop
    b done
.org 0x800
vectors:
    .space 0x280
    ldr w4, [x1, #12]
    str w4, [x1, #16]
    msr cntp_ctl_el0, xzr
    add x5, x5, #1
    eret
