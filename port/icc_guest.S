/* Interface CPU GICv3. Le distributeur de laboratoire reste en mode compatible. */
.text
    adr x0, vectors
    msr vbar_el1, x0
    mov x2, #1
    msr ICC_SRE_EL1, x2
    isb
    mrs x12, ICC_SRE_EL1
    mov x3, #2
    msr ICC_CTLR_EL1, x3
    msr ICC_BPR1_EL1, xzr
    msr ICC_PMR_EL1, x6
    isb
    mrs x13, ICC_CTLR_EL1
    mrs x14, ICC_BPR1_EL1
#ifndef OB_GICV3
    movz x8, #0x50, lsl #32
#endif
    ldr w10, [x8, #0x180]
    mov w9, #0x8000
    str w9, [x8, #0x410]
    mov w9, #0x20000
    str w9, [x8, #0x100]
    ldr w11, [x8, #0x180]
    mov x5, #0
    msr cntp_cval_el0, xzr
    msr cntp_ctl_el0, x2
    isb
    and x3, x6, #1
    msr ICC_IGRPEN1_EL1, x3
    isb
    b mixed
.org 0x80
mixed:
    mrs x15, ICC_IGRPEN1_EL1
    msr ICC_IGRPEN1_EL1, xzr
    isb
    mrs x19, ICC_IAR1_EL1
    msr ICC_EOIR1_EL1, x19
    mov x3, #0x80
    msr ICC_PMR_EL1, x3
    msr ICC_IGRPEN1_EL1, x2
    isb
    mrs x16, ICC_IGRPEN1_EL1
    mrs x20, ICC_IAR1_EL1
    msr ICC_PMR_EL1, x6
    isb
    mrs x7, ICC_PMR_EL1
    msr daifclr, #2
    isb
1:  cbz x5, 1b
    b done
.org 0x100
done:
    b done
.org 0x800
vectors:
    .space 0x280
    mrs x4, ICC_IAR1_EL1
    mrs x17, ICC_RPR_EL1
    msr ICC_EOIR1_EL1, x4
    msr cntp_ctl_el0, xzr
    mrs x18, ICC_RPR_EL1
    add x5, x5, #1
    eret
