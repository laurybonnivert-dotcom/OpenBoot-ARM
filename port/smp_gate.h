/* J614s uniquement. Une réservation arrivée à terme n'est jamais recyclée. */
#ifndef OB_SMP_GATE_H
#define OB_SMP_GATE_H

enum ob_phase {
    OB_FREE, OB_PREPARE, OB_OFFER, OB_ADMITTED,
    OB_MMU_ACK, OB_MMU_DONE, OB_INIT_ACK, OB_INIT_DONE, OB_ENTER_ACK
};

static inline int ob_move(unsigned *gate, unsigned from, unsigned to)
{
    return __atomic_compare_exchange_n(gate, &from, to, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE);
}

static inline int ob_admit(unsigned *gate)
{
    return ob_move(gate, OB_OFFER, OB_ADMITTED);
}

/* L'entrée et l'expiration se disputent la même autorisation. */
static inline int ob_cancel(unsigned *gate, unsigned failure)
{
    unsigned from = failure == OB_ENTER_ACK ? OB_OFFER : OB_PREPARE;
    return ob_move(gate, from, failure);
}

#endif
