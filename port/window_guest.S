/* Invité EL1h. X0 est l’IPA commune, X1 la génération, X2 l’UID logique.
 * Les douze cellules sont sur des lignes distinctes. */
.text
    ldar x3, [x0]
    cmp x3, x1
    b.ne error
    add x4, x0, #128
    add x5, x4, x2, lsl #7
    add x6, x2, x1, lsl #8
    mvn x7, x6
    stp x6, x7, [x5, #8]
    stlr x1, [x5]
    mov x8, #0
next:
    ldar x9, [x4]
    cmp x9, x1
    b.ne next
    ldp x10, x11, [x4, #8]
    add x12, x8, x1, lsl #8
    cmp x10, x12
    b.ne error
    mvn x12, x12
    cmp x11, x12
    b.ne error
    add x4, x4, #128
    add x8, x8, #1
    cmp x8, #12
    b.lo next
    mov x0, #1
    smc #0
error:
    mov x0, #0
    smc #0
