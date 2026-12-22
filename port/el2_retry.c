/* Banc ARM64 uniquement. Une page ADT absente sur le premier accès de PrePi. */
#include <stdint.h>
#include <stdbool.h>

#define ADT       0x851000000ull
#define BACKING   0x840000000ull
#define PREPI_LDR 0x8510c5834ull
#define READ_SYS(name, var) __asm__ volatile ("mrs %0, " #name : "=r"(var))

/* Adresses résolues par le banc à partir de la révision m1n1 épinglée. */
extern bool hv_stage2_get_leaf(uint64_t ipa, uint64_t *desc, uint8_t *shift);
extern bool hv_window_map_page(uint64_t ipa, uint64_t pa);
extern void hv_window_sync(bool invalidated);
extern volatile uint64_t retry_status;

enum { BUSY = 1, DONE, REPEATED, BAD_ACCESS, BAD_ADDRESS, BAD_PC, PRESENT, MAP_FAILED };

static __attribute__((noreturn)) void refuse(uint64_t reason)
{
    retry_status = reason;
    __builtin_trap();
}

__attribute__((section(".text.entry")))
void retry_adt(const uint64_t *regs)
{
    uint64_t esr, far, hpfar, pc, ps, desc;
    uint8_t shift;

    if (retry_status != 0)
        refuse(REPEATED);
    retry_status = BUSY;
    READ_SYS(esr_el2, esr);
    READ_SYS(far_el2, far);
    READ_SYS(hpfar_el2, hpfar);
    READ_SYS(elr_el2, pc);
    READ_SYS(spsr_el2, ps);

    /* Data Abort depuis EL1h, lecture 32 bits vers W9, traduction L3 absente.
     * Le profil est volontairement strict, y compris WnR, FnV et S1PTW à zéro. */
    if (esr != 0x93890007 || (ps & 0x1f) != 5)
        refuse(BAD_ACCESS);
    if (far != ADT || hpfar != (ADT >> 8) || regs[0] != ADT)
        refuse(BAD_ADDRESS);
    if (pc != PREPI_LDR || *(const volatile uint32_t *)pc != 0xb9400009)
        refuse(BAD_PC);
    if (hv_stage2_get_leaf(ADT, &desc, &shift))
        refuse(PRESENT);
    if (!hv_window_map_page(ADT, BACKING))
        refuse(MAP_FAILED);
    hv_window_sync(true);
    if (!hv_stage2_get_leaf(ADT, &desc, &shift) || shift != 14 || desc != (BACKING | 0x7ff))
        refuse(MAP_FAILED);

    /* _hv_return restaure les registres et ERET reprend le LDR à ELR_EL2 inchangé. */
    retry_status = DONE;
}
