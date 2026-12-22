#ifndef OB_QEMU_IRQ_H
#define OB_QEMU_IRQ_H
#include <stdint.h>

/* QEMU virt only. Flat Aff0 = UID, GICv3 without security extensions. */
#define REG32(addr) (*(volatile uint32_t *)(uintptr_t)(addr))
#define GICR(uid) (0x080a0000U + (uid) * 0x20000U)
#define INTID 3U
#define SGI_BIT (1U << INTID)
#define HIGH_ID 4U
#define BOTH (SGI_BIT | (1U << HIGH_ID))
#define LOAD(p) __atomic_load_n((p), __ATOMIC_ACQUIRE)
#define STORE(p, v) __atomic_store_n((p), (v), __ATOMIC_RELEASE)

static inline void send_sgi(uint64_t wire)
{
    __asm__ volatile ("dsb sy\n msr ICC_SGI1R_EL1, %0\n isb\n dsb sy"
                      :: "r"(wire) : "memory");
}

unsigned irq_drain(unsigned uid);
int irq_round(unsigned round, unsigned sender, uint64_t targets, int pair,
              unsigned *guests, unsigned *hosts, unsigned *trace);
#endif
