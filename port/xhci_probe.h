/* Sonde UEFI du seul banc émulé. Registres xHCI en accès 32 bits. */
#define XREG(off) (*(volatile UINT32 *)(0x502280000ULL + (off)))
typedef struct {
    UINT64 address;
    UINT32 status;
    UINT32 control;
} OB_TRB;

static volatile OB_TRB commands[16] __attribute__((aligned(64)));
static volatile OB_TRB events[16] __attribute__((aligned(64)));
static volatile OB_TRB segment __attribute__((aligned(64)));

static VOID WritePair(UINT32 off, UINT64 value)
{
    XREG(off) = (UINT32)value;
    XREG(off + 4) = (UINT32)(value >> 32);
}

#ifdef OB_HID
#include "hid_probe.h"
#endif

static BOOLEAN SubmitNoop(VOID)
{
    if (XREG(0) != 0x01000040 || XREG(20) != 0x2000 || XREG(24) != 0x1000)
        return FALSE;
    XREG(0x40) = 2;
    if (XREG(0x44) != 1 || XREG(0x40) != 0)
        return FALSE;

    segment.address = (UINTN)events;
    segment.status = 16;
    commands[0].control = (23u << 10) | 1;
    __asm__ volatile ("dsb sy" ::: "memory");
    WritePair(0x58, (UINTN)commands | 1);
    XREG(0x1028) = 1;
    WritePair(0x1030, (UINTN)&segment);
    WritePair(0x1038, (UINTN)events);
#ifdef OB_HID
    XREG(0x78) = 1;
    WritePair(0x70, (UINTN)dcbaa);
    XREG(0x440) = 0x20200; // Acquitter la connexion avant Run.
#endif
    XREG(0x40) = 5;
    XREG(0x2000) = 0;
    __asm__ volatile ("dsb sy" ::: "memory");
    /* L'événement doit déjà être en mémoire, avec IE encore fermé. */
    if (XREG(0x1020) != 1 || XREG(0x44) != 8 || !(XREG(0x1038) & 8) ||
        events[0].address != (UINTN)commands || events[0].status != (1u << 24) ||
        events[0].control != ((33u << 10) | 1))
        return FALSE;
#ifdef OB_HID
    if (!EnumerateKeyboard()) return FALSE;
#endif
#ifndef OB_XHCI_MASKED
    XREG(0x1020) = 2;
#endif
    return TRUE;
}

static BOOLEAN RetireEvent(VOID)
{
    if (XREG(0x1020) != 3 || !(XREG(0x1038) & 8))
        return FALSE;
    XREG(0x44) = 8;
    XREG(0x1020) = 3;
#ifdef OB_HID
    WritePair(0x1038, (UINTN)&events[consumed+1] | 8);
#else
    WritePair(0x1038, (UINTN)&events[1] | 8);
#endif
    __asm__ volatile ("dsb sy" ::: "memory");
    return XREG(0x1020) == 2 && XREG(0x44) == 0 && !(XREG(0x1038) & 8);
}
