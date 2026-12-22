/* Sonde de laboratoire J614s uniquement, lancée par le shell de Mu. */
#include <Uefi.h>
#include <Library/ArmSmcLib.h>
#include <Protocol/SerialIo.h>

#define VERSION  0x84000000U
#define FEATURES 0x8400000aU
#define INFO64   0xc4000004U
#define ON64     0xc4000003U
#define TARGET   0x10203U
#define POLLS    4

static INTN psci(UINTN id, UINTN arg1, UINTN arg2, UINTN arg3)
{
    ARM_SMC_ARGS args;
    // Initialiser les 18 arguments sans dépendre de la bibliothèque C.
    volatile UINT8 *word = (volatile UINT8 *)&args;
    for (UINTN i = 0; i < sizeof(args); ++i)
        word[i] = 0;
    args.Arg0 = id;
    args.Arg1 = arg1;
    args.Arg2 = arg2;
    args.Arg3 = arg3;
    ArmCallSmc(&args);
    return (INTN)args.Arg0;
}

EFI_STATUS ProbePsci(EFI_SYSTEM_TABLE *system, EFI_SERIAL_IO_PROTOCOL *serial)
{
    if (psci(VERSION, 0, 0, 0) != 0x10001 ||
        psci(FEATURES, ON64, 0, 0) || psci(FEATURES, INFO64, 0, 0) ||
        psci(FEATURES, 0xc4000023U, 0, 0) != -1)
        return EFI_UNSUPPORTED;
    for (UINTN i = 0; i < 12; ++i) {
        UINTN affinity = ((i >= 4) << 16) | ((i / 4) << 8) | (i % 4);
        if (psci(INFO64, affinity, 0, 0) != (i != 0))
            return EFI_DEVICE_ERROR;
    }
    if (psci(INFO64, 0x10204, 0, 0) != -2)
        return EFI_DEVICE_ERROR;

    // La page reste réservée au-delà de la sortie de l’application, y compris
    // en cas de réponse tardive. Aucun pointeur vers sa pile ou son image EFI.
    EFI_PHYSICAL_ADDRESS page = 0;
    EFI_STATUS status = system->BootServices->AllocatePages(
        AllocateAnyPages, EfiReservedMemoryType, 1, &page);
    if (EFI_ERROR(status)) return status;
    volatile UINT32 *code = (volatile UINT32 *)(UINTN)page;
    volatile UINT64 *ack = (volatile UINT64 *)(UINTN)(page + 16);
    code[0] = 0xf9000800; // STR X0, [X0, #16]
    code[1] = 0xd503205f; // WFE
    code[2] = 0x17ffffff; // B .-4
    *ack = 0;
    // Le modèle Unicorn a une mémoire cohérente, sans cache I/D physique.
    __asm__ volatile ("dsb ishst" ::: "memory");
    if (psci(ON64, TARGET, page, page) != 0)
        return EFI_DEVICE_ERROR;
    for (UINTN i = 0; i < POLLS; ++i) {
        INTN state = psci(INFO64, TARGET, 0, 0);
        if (state != 0 && state != 2) return EFI_DEVICE_ERROR;
        if (!state && *ack == page) {
            CHAR8 ready[] = "OB_PSCI_READY\r\n";
            UINTN size = sizeof(ready)-1;
            return serial->Write(serial, &size, ready);
        }
    }
    // Ne jamais réémettre CPU_ON après un succès sans confirmation.
    CHAR8 timeout[] = "OB_PSCI_PENDING\r\n";
    UINTN size = sizeof(timeout)-1;
    status = serial->Write(serial, &size, timeout);
    return EFI_ERROR(status) ? status : EFI_TIMEOUT;
}
