/* Application de laboratoire. L'IRQ 89 ne correspond à aucun matériel défini. */
#include <Uefi.h>
#include <Protocol/HardwareInterrupt.h>
#include <Protocol/SerialIo.h>

#ifdef OB_XHCI
#include "xhci_probe.h"
#define TEST_SPI 857
#else
#define TEST_SPI 89
#endif
#define SPI_ENABLE (0x100/4 + TEST_SPI/32)
#define SPI_DISABLE (0x180/4 + TEST_SPI/32)
#define SPI_PRIORITY (0x400/4 + TEST_SPI/4)
#ifdef OB_GIC42
#define GICD_BASE 0x5000000000ULL
#define GICC_PMR  0x5400000004ULL
#else
#define GICD_BASE 0xf00000000ULL
#define GICC_PMR  0xf30000004ULL
#endif
static EFI_HARDWARE_INTERRUPT_PROTOCOL *irq;
static volatile UINT32 calls;
static volatile EFI_STATUS completion = EFI_NOT_READY;

static VOID EFIAPI Receive(HARDWARE_INTERRUPT_SOURCE source, EFI_SYSTEM_CONTEXT context)
{
    (void)context;
#ifdef OB_XHCI
    BOOLEAN retired = source == TEST_SPI && RetireEvent();
#endif
    EFI_STATUS result = irq->EndOfInterrupt(irq, source);
    completion = source == TEST_SPI ? result : EFI_DEVICE_ERROR;
#ifdef OB_XHCI
    if (!retired) completion = EFI_DEVICE_ERROR;
#endif
    ++calls;
}

EFI_STATUS ProbeIrq(EFI_SYSTEM_TABLE *system, EFI_SERIAL_IO_PROTOCOL *serial)
{
    EFI_GUID guid = EFI_HARDWARE_INTERRUPT_PROTOCOL_GGUID;
    EFI_STATUS status = system->BootServices->LocateProtocol(&guid, NULL, (VOID **)&irq);
    if (EFI_ERROR(status)) return status;
#ifdef OB_ICC
    UINT64 sre, pmr1, group, running;
    __asm__ volatile ("mrs %0, ICC_SRE_EL1" : "=r"(sre));
    __asm__ volatile ("mrs %0, ICC_PMR_EL1" : "=r"(pmr1));
    __asm__ volatile ("mrs %0, ICC_IGRPEN1_EL1" : "=r"(group));
    __asm__ volatile ("mrs %0, ICC_RPR_EL1" : "=r"(running));
    if (sre != 1 || pmr1 != 0xf8 || group != 1 || running != 0xff)
        return EFI_DEVICE_ERROR;
#endif
#ifdef OB_IRQ_DIST
    volatile UINT32 *dist = (volatile UINT32 *)GICD_BASE;
#ifdef OB_GICV3
    volatile UINT32 *private = (volatile UINT32 *)0x5100010000ULL;
    const UINT32 enabled = 0x12, disabled = 0x10;
    if (dist[0] != enabled || private[0x100/4] != (1u << 17) ||
        private[0x180/4] != (1u << 17) || dist[SPI_ENABLE] != 0 ||
        private[0x410/4] != 0x8000 || dist[SPI_PRIORITY] != 0x8000)
        return EFI_DEVICE_ERROR;
#else
    const UINT32 enabled = 1, disabled = 0;
    if (dist[0] != 1 || dist[0x100/4] != (1u << 17) ||
        dist[0x180/4] != (1u << 17) || dist[SPI_ENABLE] != 0 ||
        dist[0x410/4] != 0x8000 || dist[SPI_PRIORITY] != 0x8000 ||
        dist[0x858/4] != 0x100)
        return EFI_DEVICE_ERROR;
#endif
    dist[0] = disabled;
    __asm__ volatile ("dsb sy\n\tisb" ::: "memory");
#endif
#ifdef OB_IRQ_DELAY
#ifdef OB_ICC
    /* Garder le minuteur et le SPI en attente sur le seul primaire. */
    __asm__ volatile ("msr ICC_IGRPEN1_EL1, xzr" ::: "memory");
#else
    /* GICC_PMR du seul FD de laboratoire. Laisser le SPI en attente
     * jusqu'au rétablissement du seuil par la sonde, y compris sur erreur. */
    volatile UINT32 *pmr = (volatile UINT32 *)GICC_PMR;
    UINT32 saved = *pmr;
    *pmr = 0x80;
#endif
    __asm__ volatile ("dsb sy\n\tisb" ::: "memory");
#endif
    status = irq->RegisterInterruptSource(irq, TEST_SPI, Receive);
#ifdef OB_IRQ_DIST
    BOOLEAN masked = !calls && dist[0] == disabled && dist[SPI_DISABLE] == (1u << (TEST_SPI % 32));
    dist[0] = enabled;
    __asm__ volatile ("dsb sy\n\tisb" ::: "memory");
#endif
#ifdef OB_XHCI
    BOOLEAN submitted = !EFI_ERROR(status) && !calls && SubmitNoop();
#endif
#ifdef OB_IRQ_DELAY
    BOOLEAN early = calls != 0;
#ifdef OB_ICC
    __asm__ volatile ("msr ICC_IGRPEN1_EL1, %0" :: "r"(group) : "memory");
#else
    *pmr = saved;
#endif
    __asm__ volatile ("dsb sy\n\tisb" ::: "memory");
#endif
    if (EFI_ERROR(status)) return status;

    CHAR8 ready[] = "OB_IRQ_READY\r\n";
    UINTN size = sizeof(ready)-1;
    status = serial->Write(serial, &size, ready);
    for (UINTN i = 0; i < 1000000 && !calls; ++i)
        __asm__ volatile ("yield");
#ifdef OB_XHCI
    XREG(0x40) = 0;
    XREG(0x40) = 2;
#endif
    EFI_STATUS removed = irq->RegisterInterruptSource(irq, TEST_SPI, NULL);
    if (EFI_ERROR(removed)) return removed;
#ifdef OB_XHCI
    if (!submitted || XREG(0x44) != 1 || XREG(0x1020)) return EFI_DEVICE_ERROR;
#endif
#ifdef OB_IRQ_DIST
    if (!masked || dist[0] != enabled || dist[SPI_ENABLE] || dist[SPI_DISABLE])
        return EFI_DEVICE_ERROR;
#endif
    if (EFI_ERROR(status)) return status;
#ifdef OB_IRQ_DELAY
    if (early) return EFI_DEVICE_ERROR;
#endif
    if (calls != 1) return calls ? EFI_DEVICE_ERROR : EFI_TIMEOUT;
    if (EFI_ERROR(completion)) return completion;
    CHAR8 success[] = "OB_IRQ_OK\r\n";
    size = sizeof(success)-1;
    return serial->Write(serial, &size, success);
}
