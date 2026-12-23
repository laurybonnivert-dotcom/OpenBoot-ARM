/* Application de laboratoire. L'IRQ 89 ne correspond à aucun matériel défini. */
#include <Uefi.h>
#include <Protocol/HardwareInterrupt.h>
#include <Protocol/SerialIo.h>

#define TEST_SPI 89
static EFI_HARDWARE_INTERRUPT_PROTOCOL *irq;
static volatile UINT32 calls;
static volatile EFI_STATUS completion = EFI_NOT_READY;

static VOID EFIAPI Receive(HARDWARE_INTERRUPT_SOURCE source, EFI_SYSTEM_CONTEXT context)
{
    (void)context;
    EFI_STATUS result = irq->EndOfInterrupt(irq, source);
    completion = source == TEST_SPI ? result : EFI_DEVICE_ERROR;
    ++calls;
}

EFI_STATUS ProbeIrq(EFI_SYSTEM_TABLE *system, EFI_SERIAL_IO_PROTOCOL *serial)
{
    EFI_GUID guid = EFI_HARDWARE_INTERRUPT_PROTOCOL_GGUID;
    EFI_STATUS status = system->BootServices->LocateProtocol(&guid, NULL, (VOID **)&irq);
    if (EFI_ERROR(status)) return status;
#ifdef OB_IRQ_DELAY
    /* GICC_PMR du seul FD de laboratoire. Laisser le SPI en attente
     * jusqu'au rétablissement du seuil par la sonde, y compris sur erreur. */
    volatile UINT32 *pmr = (volatile UINT32 *)0xf30000004ULL;
    UINT32 saved = *pmr;
    *pmr = 0x80;
    __asm__ volatile ("dsb sy\n\tisb" ::: "memory");
#endif
    status = irq->RegisterInterruptSource(irq, TEST_SPI, Receive);
#ifdef OB_IRQ_DELAY
    BOOLEAN early = calls != 0;
    *pmr = saved;
    __asm__ volatile ("dsb sy\n\tisb" ::: "memory");
#endif
    if (EFI_ERROR(status)) return status;

    CHAR8 ready[] = "OB_IRQ_READY\r\n";
    UINTN size = sizeof(ready)-1;
    status = serial->Write(serial, &size, ready);
    for (UINTN i = 0; i < 1000000 && !calls; ++i)
        __asm__ volatile ("yield");
    EFI_STATUS removed = irq->RegisterInterruptSource(irq, TEST_SPI, NULL);
    if (EFI_ERROR(removed)) return removed;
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
