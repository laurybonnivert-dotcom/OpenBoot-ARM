/* Commande du shell de laboratoire. Un lot contient 65 536 entiers consécutifs. */
#include <Protocol/ShellParameters.h>

static EFI_STATUS command_args(EFI_HANDLE image, EFI_SYSTEM_TABLE *system, UINTN *batches)
{
    EFI_GUID guid = EFI_SHELL_PARAMETERS_PROTOCOL_GUID;
    EFI_SHELL_PARAMETERS_PROTOCOL *args = NULL;
    EFI_STATUS rc = system->BootServices->HandleProtocol(image, &guid, (VOID **)&args);
    if (EFI_ERROR(rc)) return rc;
    if (!args || args->Argc != 3 || !args->Argv || !args->Argv[1] || !args->Argv[2])
        return EFI_INVALID_PARAMETER;
    const CHAR16 *name = args->Argv[1];
    if (name[0] != 's' || name[1] != 'u' || name[2] != 'm' || name[3])
        return EFI_INVALID_PARAMETER;
    UINTN count = 0;
    for (const CHAR16 *s = args->Argv[2]; *s; ++s) {
        if (*s < '0' || *s > '9') return EFI_INVALID_PARAMETER;
        count = count * 10 + *s - '0';
        if (count > 1024) return EFI_INVALID_PARAMETER;
    }
    if (!count) return EFI_INVALID_PARAMETER;
    *batches = count;
    return EFI_SUCCESS;
}

static EFI_STATUS run_command(EFI_SERIAL_IO_PROTOCOL *serial, UINTN primary,
                              const EFI_PHYSICAL_ADDRESS *pages, UINTN batches)
{
    CHAR8 start[] = "OB_SUM_BEGIN\r\n";
    UINTN len = sizeof(start)-1;
    EFI_STATUS rc = serial->Write(serial, &len, start);
    if (EFI_ERROR(rc) || len != sizeof(start)-1) return EFI_DEVICE_ERROR;

    // Verrou privé du résultat dans la page réservée du lecteur CPU 4.
    // 0 = libre, 1..5 = CPU + 1. Aucun service Mu dans la section critique.
    UINTN record = pages[3];
    UINT64 expected = 0;
    if (!__atomic_compare_exchange_n(&FIELD(record, 3104), &expected, 1, FALSE,
                                     __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE))
        return EFI_ACCESS_DENIED;
    FIELD(record, 3112) = ~(UINT64)0;
    FIELD(record, 3120) = 0;
    __atomic_store_n(&FIELD(record, 232), 4, __ATOMIC_RELEASE);
    FIELD(primary, 240) = batches;
    for (UINTN i = 0; i < 3; ++i)
        __atomic_store_n(&FIELD(pages[i], 232), i+1, __ATOMIC_RELEASE);
    UINTN owner = ObCheckpoint(primary);
    if (owner < 1 || owner > 4 || FIELD(primary, 144) != owner)
        return EFI_DEVICE_ERROR;

    // Le seul retour autorisé sur la pile peut hériter du verrou.
    // Conserver le verrou en cas d’incohérence pour isoler le résultat.
    expected = 1;
    if (!__atomic_compare_exchange_n(&FIELD(record, 3104), &expected, owner, FALSE,
                                     __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE) ||
        FIELD(record, 3112) != ~(UINT64)0 || FIELD(record, 3120))
        return EFI_COMPROMISED_DATA;

    // Les deux cases alternent. La publication du numéro de lot suit la somme.
    UINT64 done = __atomic_load_n(&FIELD(primary, 136), __ATOMIC_ACQUIRE);
    if (!done || done > batches) return EFI_COMPROMISED_DATA;
    UINT64 sum = FIELD(primary, 3072 + (done & 1) * 8);
    UINT64 n = done << 16;
    if (sum != n * (n + 1) / 2) return EFI_COMPROMISED_DATA;

    // Un lot interrompu est recalculé en entier, sans effet externe intermédiaire.
    volatile UINT64 value = sum;
    UINT64 end = (UINT64)batches << 16;
    while (n < end)
        value += ++n;
    if (value != end * (end + 1) / 2) return EFI_COMPROMISED_DATA;

    FIELD(record, 3112) = value;
    FIELD(record, 3120) = owner;
    __atomic_store_n(&FIELD(record, 3104), 0, __ATOMIC_RELEASE);

    CHAR8 result[] = "OB_SUM_END CPU0 0000 0000000000000000\r\n";
    result[14] = '0' + owner - 1;
    for (UINTN i = 20; i > 16; --i, done /= 10)
        result[i-1] = '0' + done % 10;
    sum = value;
    for (UINTN i = 37; i > 21; --i, sum /= 10)
        result[i-1] = '0' + sum % 10;
    len = sizeof(result)-1;
    rc = serial->Write(serial, &len, result);
    return EFI_ERROR(rc) || len != sizeof(result)-1 ? EFI_DEVICE_ERROR : EFI_SUCCESS;
}
