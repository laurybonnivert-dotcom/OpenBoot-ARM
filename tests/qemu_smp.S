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
    mrs x1, mpidr_el1
    bl run_cpu
parked:
    wfi
    b parked

.global psci
psci:
    hvc #0
    ret
