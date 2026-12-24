/* Sonde exécutée par le shell. Le pilote de Mu enregistre et acquitte la SGI locale. */
#include <Uefi.h>
#include <Protocol/HardwareInterrupt.h>
#include <Protocol/SerialIo.h>

static EFI_HARDWARE_INTERRUPT_PROTOCOL *irq;
static volatile UINT32 calls;
static volatile EFI_STATUS completion = EFI_NOT_READY;

static VOID EFIAPI Receive(HARDWARE_INTERRUPT_SOURCE source, EFI_SYSTEM_CONTEXT context)
{
    (void)context;
    completion = irq->EndOfInterrupt(irq, source);
    if (source != 3) completion = EFI_DEVICE_ERROR;
    ++calls;
}

static VOID Send(UINT64 value)
{
    __asm__ volatile ("dsb ishst\n\tmsr ICC_SGI1R_EL1, %0\n\tisb" :: "r"(value) : "memory");
}

EFI_STATUS ProbeIrq(EFI_SYSTEM_TABLE *system, EFI_SERIAL_IO_PROTOCOL *serial)
{
    EFI_GUID guid = EFI_HARDWARE_INTERRUPT_PROTOCOL_GGUID;
    EFI_STATUS status = system->BootServices->LocateProtocol(&guid, NULL, (VOID **)&irq);
    if (EFI_ERROR(status)) return status;
    status = irq->RegisterInterruptSource(irq, 3, Receive);
    if (EFI_ERROR(status)) return status;
    /* Liste vide, affinité inconnue et bloc Aff0 non disponible. */
    Send(5ULL << 24);
    Send((5ULL << 24) | (4ULL << 16) | 1);
    Send((1ULL << 44) | (5ULL << 24) | 1);
#ifndef OB_LIVE
    /* Aff2=1, Aff1=2, Aff0=1 et 3. Deux envois avant réception. */
    UINT64 targets = (1ULL << 32) | (5ULL << 24) | (2ULL << 16) | 10;
    Send(targets);
    Send(targets);
#endif
    Send((1ULL << 40) | (7ULL << 24));
    Send((3ULL << 24) | 1);
    for (UINTN i = 0; i < 1000000 && !calls; ++i)
        __asm__ volatile ("yield");
    status = irq->RegisterInterruptSource(irq, 3, NULL);
    if (EFI_ERROR(status)) return status;
    if (calls != 1 || EFI_ERROR(completion)) return EFI_DEVICE_ERROR;
    CHAR8 msg[] = "OB_SGI_OK\r\n";
    UINTN size = sizeof(msg)-1;
    return serial->Write(serial, &size, msg);
}
