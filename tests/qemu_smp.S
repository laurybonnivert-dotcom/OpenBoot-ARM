/* QEMU virt only, no UEFI, no host devices. One 4 KiB stack per vCPU. */
.section .text.start,"ax"
.global _start
_start:
    mov x0, #0
.global secondary
secondary:
    msr daifset, #2
    cmp x0, #12
    b.hs parked
    ldr x1, =stack_base
    add x1, x1, x0, lsl #12
    add sp, x1, #4096
    ldr x1, =vectors
    msr vbar_el1, x1
    isb
    mrs x1, mpidr_el1
    bl run_cpu
parked:
    wfi
    b parked

.global psci
psci:
    hvc #0
    ret

/* Each slot spans 128 bytes. Unexpected vectors park until the host timeout. */
.balign 2048
vectors:
.rept 5
    b parked
    .space 124
.endr
    b irq_entry
    .space 124
.rept 10
    b parked
    .space 124
.endr

/* Clang -mgeneral-regs-only. Save caller-clobbered registers, x18 and LR.
 * ELR and SPSR stay in the CPU, with nested IRQs masked until ERET. */
irq_entry:
    stp x0, x1, [sp, #-160]!
    stp x2, x3, [sp, #16]
    stp x4, x5, [sp, #32]
    stp x6, x7, [sp, #48]
    stp x8, x9, [sp, #64]
    stp x10, x11, [sp, #80]
    stp x12, x13, [sp, #96]
    stp x14, x15, [sp, #112]
    stp x16, x17, [sp, #128]
    stp x18, x30, [sp, #144]
    mrs x0, mpidr_el1
    and x0, x0, #255
    cmp x0, #12
    b.hs parked
    bl irq_handler
    ldp x18, x30, [sp, #144]
    ldp x16, x17, [sp, #128]
    ldp x14, x15, [sp, #112]
    ldp x12, x13, [sp, #96]
    ldp x10, x11, [sp, #80]
    ldp x8, x9, [sp, #64]
    ldp x6, x7, [sp, #48]
    ldp x4, x5, [sp, #32]
    ldp x2, x3, [sp, #16]
    ldp x0, x1, [sp], #160
    eret
