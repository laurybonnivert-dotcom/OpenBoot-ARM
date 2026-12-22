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

static EFI_STATUS reserve_entry(EFI_SYSTEM_TABLE *system, EFI_PHYSICAL_ADDRESS *entry)
{
    // Conserver chaque page, même après un refus. Un réveil peut être tardif.
    EFI_PHYSICAL_ADDRESS page = 0;
    EFI_STATUS status = system->BootServices->AllocatePages(
        AllocateAnyPages, EfiReservedMemoryType, 1, &page);
    if (EFI_ERROR(status)) return status;
    volatile UINT32 *code = (volatile UINT32 *)(UINTN)page;
    code[0] = 0xf9000800; // STR X0, [X0, #16]
    code[1] = 0xd503205f; // WFE
    code[2] = 0x17ffffff; // B .-4
    *(volatile UINT64 *)(UINTN)(page + 16) = 0;
    // Unicorn ne modélise pas les caches I/D physiques.
    __asm__ volatile ("dsb ishst" ::: "memory");
    *entry = page;
    return EFI_SUCCESS;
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

#ifdef OB_ACTIVE
    // CPU 0 reste dans Mu pendant que les onze autres gagnent leur entrée EL1.
    const UINTN ids[] = {1, 2, 3, 0x10100, 0x10101, 0x10102, 0x10103,
                         0x10200, 0x10201, 0x10202, 0x10203};
    EFI_PHYSICAL_ADDRESS pages[11];
    for (UINTN i = 0; i < 11; ++i) {
        EFI_STATUS rc = reserve_entry(system, &pages[i]);
        if (EFI_ERROR(rc)) return rc;
        if (psci(ON64, ids[i], pages[i], pages[i])) return EFI_DEVICE_ERROR;
    }
    for (UINTN i = 0; i < 11; ++i) {
        INTN state = psci(INFO64, ids[i], 0, 0);
        if (state < 0 || state > 2) return EFI_DEVICE_ERROR;
    }

    volatile UINT64 *progress = (volatile UINT64 *)(UINTN)(pages[0] + 24);
    for (UINTN round = 1; round <= 8192; ++round) {
        *progress = round;
        __asm__ volatile ("dmb ish" ::: "memory");
        UINTN count = 0;
        for (UINTN i = 0; i < 11; ++i)
            count += *(volatile UINT64 *)(UINTN)(pages[i] + 16) == pages[i];
        if (count == 11) break;
    }

    UINTN offline = 0, silent = 0, waiting = 0;
    for (UINTN i = 0; i < 11; ++i) {
        INTN state = psci(INFO64, ids[i], 0, 0);
        __asm__ volatile ("dmb ishld" ::: "memory");
        UINT64 ack = *(volatile UINT64 *)(UINTN)(pages[i] + 16);
        // ON peut être publié entre la consultation et la lecture de la page.
        if (state == 2 && ack == pages[i]) state = psci(INFO64, ids[i], 0, 0);
        if (ack && (ack != pages[i] || state != 0)) return EFI_DEVICE_ERROR;
        if (state == 1) offline |= 1U << i;
        else if (state == 2) waiting |= 1U << i;
        else if (state != 0) return EFI_DEVICE_ERROR;
        else if (!ack) silent |= 1U << i;
    }
    // Après ON, la cible peut encore écrire. Ne jamais libérer ni réaffecter la page.
    CHAR8 ready[] = "OB_MU_ELEVEN_OK\r\n";
    CHAR8 isolated[] = "OB_MU_TEN_ONE_OFF\r\n";
    CHAR8 missing[] = "OB_MU_TEN_ONE_SILENT\r\n";
    CHAR8 pending[] = "OB_MU_TEN_ONE_PENDING\r\n";
    UINTN failed = offline | silent | waiting;
    if (failed && (failed & (failed-1))) return EFI_TIMEOUT;
    CHAR8 *message = ready;
    UINTN size = sizeof(ready)-1;
    if (offline) {
        message = isolated;
        size = sizeof(isolated)-1;
    } else if (silent) {
        message = missing;
        size = sizeof(missing)-1;
    } else if (waiting) {
        message = pending;
        size = sizeof(pending)-1;
    }
    EFI_STATUS rc = serial->Write(serial, &size, message);
    return EFI_ERROR(rc) || !failed ? rc : EFI_TIMEOUT;
#elif defined(OB_PARALLEL)
    // Publier les cinq entrées avant d’attendre la première confirmation.
    const UINTN ids[] = {0x10103, 0x10200, 0x10201, 0x10202, 0x10203};
    EFI_PHYSICAL_ADDRESS pages[5];
    for (UINTN i = 0; i < 5; ++i) {
        EFI_STATUS rc = reserve_entry(system, &pages[i]);
        if (EFI_ERROR(rc)) return rc;
        if (psci(ON64, ids[i], pages[i], pages[i])) return EFI_DEVICE_ERROR;
    }
    UINTN done = 0, lost = 0;
    for (UINTN round = 0; round < POLLS && (done | lost) != 31; ++round) {
        for (UINTN i = 0; i < 5; ++i) {
            UINTN bit = 1U << i;
            if ((done | lost) & bit) continue;
            INTN state = psci(INFO64, ids[i], 0, 0);
            __asm__ volatile ("dmb ishld" ::: "memory");
            UINT64 ack = *(volatile UINT64 *)(UINTN)(pages[i] + 16);
            if (!state && ack == pages[i]) done |= bit;
            else if (state == 1 && !ack) lost |= bit;
            else if (state != 0 && state != 2) return EFI_DEVICE_ERROR;
        }
    }
    if ((done | lost) != 31) return EFI_TIMEOUT;
    CHAR8 all[] = "OB_MU_FIVE_OK\r\n";
    CHAR8 four[] = "OB_MU_FOUR_OK_ONE_OFF\r\n";
    if (lost && lost != 16) return EFI_DEVICE_ERROR;
    UINTN size = lost ? sizeof(four)-1 : sizeof(all)-1;
    EFI_STATUS rc = serial->Write(serial, &size, lost ? four : all);
    return EFI_ERROR(rc) || !lost ? rc : EFI_TIMEOUT;
#else
    EFI_PHYSICAL_ADDRESS page;
#ifdef OB_RECOVERY
    // Le banc retient cinq réponses différentes, une seule panne par CPU.
    const UINTN faults[] = {1, 2, 3, 0x10100, 0x10101};
    for (UINTN i = 0; i < sizeof(faults)/sizeof(faults[0]); ++i) {
        EFI_STATUS rc = reserve_entry(system, &page);
        if (EFI_ERROR(rc)) return rc;
        if (psci(ON64, faults[i], page, page) != -6 ||
            psci(INFO64, faults[i], 0, 0) != 1 ||
            psci(ON64, faults[i], page, page + 16) != -3)
            return EFI_DEVICE_ERROR;
    }
#endif
    EFI_STATUS status = reserve_entry(system, &page);
    if (EFI_ERROR(status)) return status;
    volatile UINT64 *ack = (volatile UINT64 *)(UINTN)(page + 16);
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
#endif
}
