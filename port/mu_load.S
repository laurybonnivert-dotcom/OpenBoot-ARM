/* Routine sans pile ni relogement. X0 désigne une page privée du banc Mu. */
.text
.p2align 2
.globl ObLoad
.globl ObLoadEnd
ObLoad:
    mov x1, x0
    mov x2, #0
    mov x3, #0
1:
    mov x4, #4096
2:
    add x2, x2, #1
    add x1, x1, x2
    str x1, [x0, #128]
    ldr x1, [x0, #128]
    subs x4, x4, #1
    b.ne 2b
    add x3, x3, #1
    dmb ish
    str x3, [x0, #136]
    ldr x5, [x0, #144]
    cbz x5, 1b
    dmb ish
    str x2, [x0, #160]
    ldr x5, [x0, #152]
    cbnz x5, 3f
    add x5, x0, #8
    br x5
3:
    ret
ObLoadEnd:
