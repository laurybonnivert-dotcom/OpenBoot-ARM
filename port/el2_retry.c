/* Banc ARM64 uniquement. Une page ADT absente sur le premier accès de PrePi. */
#include <stdint.h>
#include <stdbool.h>

#define ADT       0x851000000ull
#define BACKING   0x840000000ull
#define PREPI_LDR 0x8510c5834ull
#define READ_SYS(name, var) __asm__ volatile ("mrs %0, " #name : "=r"(var))

#ifndef OB_LINKED
#define OB_LAB_TEXT
/* Adresses résolues par le banc à partir de la révision m1n1 épinglée. */
extern bool hv_stage2_get_leaf(uint64_t ipa, uint64_t *desc, uint8_t *shift);
extern bool hv_window_map_page(uint64_t ipa, uint64_t pa);
extern void hv_window_sync(bool invalidated);
#endif
extern volatile uint64_t retry_status;
#ifdef CHAIN_DABORT
extern bool hv_handle_dabort(uint64_t *ctx);
#endif

enum { BUSY = 1, DONE, REPEATED, BAD_ACCESS, BAD_ADDRESS, BAD_PC, PRESENT, MAP_FAILED, BAD_SOURCE,
       RESTORE_FAILED, VERIFY_FAILED, HANDLER_FAILED };

static bool refuse(uint64_t reason)
{
    retry_status = reason;
#if defined(CHAIN_DABORT) || defined(OB_LINKED)
    /* L’appelant choisit le traitement terminal du refus. */
    return false;
#else
    __builtin_trap();
#endif
}

#ifdef REMAP_BOOT_ARGS
#define BOOT_ARGS 0x8533e8000ull
#define NEW_ARGS  0x840004000ull

/* Un seul vCPU, deux tables L3 déjà préparées, aucune allocation en exception. */
OB_LAB_TEXT static bool replace_args(void)
{
    uint64_t desc;
    uint8_t shift;

    if (!hv_stage2_get_leaf(BOOT_ARGS, &desc, &shift) ||
        shift != 14 || desc != (BOOT_ARGS | 0x7ff) ||
        hv_stage2_get_leaf(NEW_ARGS, &desc, &shift))
        return refuse(BAD_SOURCE);

    /* Break-before-make. Vider la traduction avant de publier la nouvelle. */
    if (!hv_window_map_page(BOOT_ARGS, 0))
        return refuse(MAP_FAILED);
    hv_window_sync(true);
    if (hv_stage2_get_leaf(BOOT_ARGS, &desc, &shift))
        return refuse(VERIFY_FAILED);
#ifdef OB_LINKED
    if (!ob_lab_slot_is(BOOT_ARGS, 0))
        return refuse(VERIFY_FAILED);
#endif
    if (!hv_window_map_page(BOOT_ARGS, NEW_ARGS))
        return refuse(MAP_FAILED);
    hv_window_sync(false);
    if (!hv_stage2_get_leaf(BOOT_ARGS, &desc, &shift) ||
        shift != 14 || desc != (NEW_ARGS | 0x7ff))
        return refuse(VERIFY_FAILED);
    return true;
}
#endif

#ifdef OB_LINKED
#include "el2_restore.h"

OB_LAB_TEXT static bool retry_adt(struct exc_info *ctx, bool allow_retry)
#else
__attribute__((section(".text.entry")))
bool retry_adt(uint64_t *regs)
#endif
{
#ifdef OB_LINKED
    const u64 *regs = ctx->regs;
#endif
    uint64_t esr, far, hpfar, pc, ps, desc;
    uint8_t shift;

    if (retry_status != 0)
        return refuse(REPEATED);
    retry_status = BUSY;
    READ_SYS(esr_el2, esr);
    READ_SYS(far_el2, far);
    READ_SYS(hpfar_el2, hpfar);
    READ_SYS(elr_el2, pc);
    READ_SYS(spsr_el2, ps);

#ifdef OB_LINKED
    if (ctx->spsr != ps || ctx->elr != pc || ctx->esr != esr || ctx->far != far)
        return refuse(BAD_ACCESS);
#elif defined(CHAIN_DABORT)
    /* Préfixe de struct exc_info, après les 32 emplacements de registres. */
    if (regs[32] != ps || regs[33] != pc || regs[34] != esr || regs[35] != far)
        return refuse(BAD_ACCESS);
#endif
    /* Data Abort depuis EL1h, lecture 32 bits vers W9, traduction L3 absente.
     * Le profil est volontairement strict, y compris WnR, FnV et S1PTW à zéro. */
    if (esr != 0x93890007 || (ps & 0x1f) != 5)
        return refuse(BAD_ACCESS);
    if (far != ADT || hpfar != (ADT >> 8) || regs[0] != ADT)
        return refuse(BAD_ADDRESS);
    if (pc != PREPI_LDR || *(const volatile uint32_t *)pc != 0xb9400009)
        return refuse(BAD_PC);
    if (hv_stage2_get_leaf(ADT, &desc, &shift))
        return refuse(PRESENT);
#ifdef OB_LINKED
    if (!ob_lab_slot_is(ADT, 0))
        return refuse(BAD_SOURCE);
    if (!ob_lab_apply(allow_retry))
        return false;
#else
#ifdef REMAP_BOOT_ARGS
    if (!replace_args())
        return false;
#endif
    if (!hv_window_map_page(ADT, BACKING))
        return refuse(MAP_FAILED);
    /* L'ADT est absent depuis l'entrée. En mode remap le TLBI a déjà eu lieu. */
#ifdef REMAP_BOOT_ARGS
    hv_window_sync(false);
#else
    hv_window_sync(true);
#endif
    if (!hv_stage2_get_leaf(ADT, &desc, &shift) || shift != 14 || desc != (BACKING | 0x7ff))
        return refuse(VERIFY_FAILED);
#endif
    retry_status = DONE;
#ifdef CHAIN_DABORT
    /* Le gestionnaire m1n1 retrouve la traduction et compense lui-même
     * l’avancement d’ELR effectué dans hv_exc_sync. */
    return hv_handle_dabort(regs);
#else
    return true;
#endif
}
