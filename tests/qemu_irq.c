/* QEMU virt at EL1. One writer per slot. IRQ entry masks nested interrupts. */
#include "qemu_irq.h"
#include "topology.h"

#define PENDING(uid) REG32(GICR(uid) + 0x10200)
#define ACTIVE(uid) REG32(GICR(uid) + 0x10300)

struct events {
    unsigned count, trace, replayed, error;
};
static volatile struct events events[OB_VCPUS];

/* Called only from the current-EL, SPx IRQ vector. */
void irq_handler(unsigned uid)
{
    volatile struct events *e = &events[uid];
    uint64_t iar, priority;
    __asm__ volatile ("mrs %0, ICC_IAR1_EL1\n dsb sy\n mrs %1, ICC_RPR_EL1"
                      : "=r"(iar), "=r"(priority) :: "memory");
    if (iar != INTID && iar != HIGH_ID) {
        e->error = 1;
        return;
    }
    unsigned bit = 1U << iar;
    unsigned programmed = *(volatile uint8_t *)(GICR(uid) + 0x10400UL + iar);
    if ((ACTIVE(uid) & BOTH) != bit || priority != programmed) e->error = 1;

    /* Reassert once while active. The second delivery must survive EOI. */
    if (iar == HIGH_ID && !e->replayed) {
        e->replayed = 1;
        send_sgi((HIGH_ID << 24) | (1U << uid));
        if (!(PENDING(uid) & bit) || !(ACTIVE(uid) & bit)) e->error = 1;
    }
    /* Pending equal/lower priorities must not preempt the current one.
     * With the controlled pair there is never a higher priority pending. */
    uint64_t nested;
    __asm__ volatile ("mrs %0, ICC_IAR1_EL1\n dsb sy" : "=r"(nested) :: "memory");
    if (nested != 1023) e->error = 1;
    __asm__ volatile ("msr ICC_EOIR1_EL1, %0\n isb\n dsb sy" :: "r"(iar) : "memory");
    if (ACTIVE(uid) & BOTH) e->error = 1;
    e->trace = (e->trace << 4) | (unsigned)iar;
    ++e->count;
}

unsigned irq_drain(unsigned uid)
{
    volatile struct events *e = &events[uid];
    e->count = e->trace = e->replayed = e->error = 0;
    unsigned pending = PENDING(uid) & 0xffff;
    if (pending & ~BOTH) return UINT32_MAX;
    unsigned count = !!(pending & SGI_BIT) + 2 * !!(pending & (1U << HIGH_ID));
    /* Only the vector reads IAR here. The runner bounds a missing exception. */
    __asm__ volatile ("msr daifclr, #2\n isb" ::: "memory");
    while (e->count < count && !e->error) __asm__ volatile ("yield");
    __asm__ volatile ("msr daifset, #2\n isb" ::: "memory");
    if (e->error || e->count != count || ((PENDING(uid) | ACTIVE(uid)) & 0xffff))
        return UINT32_MAX;
    return e->trace;
}
