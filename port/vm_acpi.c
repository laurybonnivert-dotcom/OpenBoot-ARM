/* QEMU-only ACPI publication test. No disk, network or variable services. */
#include <Uefi.h>
#include <Guid/Acpi.h>
#include <IndustryStandard/Acpi63.h>
#include <Protocol/AcpiTable.h>
#include "samples.h"

typedef EFI_ACPI_DESCRIPTION_HEADER SDT;
typedef EFI_ACPI_6_3_ROOT_SYSTEM_DESCRIPTION_POINTER RSDP;
static const EFI_GUID acpi_guid = EFI_ACPI_TABLE_GUID;
static EFI_GUID protocol_guid = EFI_ACPI_TABLE_PROTOCOL_GUID;
static EFI_SYSTEM_TABLE *st;
static UINT64 original[128];
static UINT32 crc[128];
static UINTN initial_count;
static BOOLEAN partial_test;

static BOOLEAN equal(const VOID *a, const VOID *b, UINTN size)
{
    const UINT8 *left = a, *right = b;
    for (UINTN i = 0; i < size; ++i)
        if (left[i] != right[i]) return FALSE;
    return TRUE;
}

static BOOLEAN checksum(const VOID *ptr, UINTN length)
{
    const UINT8 *bytes = ptr;
    UINT8 sum = 0;
    for (UINTN i = 0; i < length; ++i) sum += bytes[i];
    return !sum;
}

static BOOLEAN valid(const SDT *table)
{
    return table && table->Length >= sizeof(*table) && table->Length <= 1024*1024 &&
           checksum(table, table->Length);
}

/* The firmware may replace the RSDP and XSDT after every protocol operation. */
static const SDT *find_xsdt(VOID)
{
    for (UINTN i = 0; i < st->NumberOfTableEntries; ++i) {
        const EFI_CONFIGURATION_TABLE *entry = &st->ConfigurationTable[i];
        if (!equal(&entry->VendorGuid, &acpi_guid, sizeof(acpi_guid))) continue;
        const RSDP *root = entry->VendorTable;
        if (!root || !equal(root, "RSD PTR ", 8) || root->Revision < 2 ||
            root->Length != sizeof(*root) || !checksum(root, 20) ||
            !checksum(root, sizeof(*root))) return NULL;
        const SDT *xsdt = (const SDT *)(UINTN)root->XsdtAddress;
        if (valid(xsdt) && equal(xsdt, "XSDT", 4) &&
            (xsdt->Length - sizeof(*xsdt)) % 8 == 0) return xsdt;
    }
    return NULL;
}

/* QEMU virt has contiguous Aff0 values even with three SMP clusters.
 * Compare its live GICCs to the lab fixture without changing either MADT. */
static BOOLEAN compare_cpus(const SDT *madt)
{
    const UINT8 *bytes = (const UINT8 *)madt;
    UINT32 seen = 0, differences = 0;
    for (UINTN off = 44; off < madt->Length; ) {
        const UINT8 *entry = bytes + off;
        UINTN left = madt->Length - off;
        if (left < 2 || entry[1] < 2 || entry[1] > left) return FALSE;
        if (entry[0] == 11) {
            const EFI_ACPI_6_3_GIC_STRUCTURE *live = (const VOID *)entry;
            if (entry[1] != sizeof(*live)) return FALSE;
            UINT32 uid = live->AcpiProcessorUid;
            if (uid >= 12 || !(live->Flags & 1) || (seen & (1U << uid)) || live->MPIDR != uid)
                return FALSE;
            UINTN pos = 44 + uid * sizeof(*live);
            if (pos + sizeof(*live) > samples[0].length) return FALSE;
            const EFI_ACPI_6_3_GIC_STRUCTURE *lab = (const VOID *)(samples[0].payload + pos);
            if (lab->Type != 11 || lab->Length != sizeof(*live) || lab->AcpiProcessorUid != uid)
                return FALSE;
            if (lab->MPIDR != live->MPIDR) differences |= 1U << uid;
            seen |= 1U << uid;
        }
        off += entry[1];
    }
    return seen == 0xfff && differences == 0xff0;
}

static BOOLEAN verify(BOOLEAN snapshot, UINTN added)
{
    const SDT *xsdt = find_xsdt();
    if (!xsdt) return FALSE;
    UINTN count = (xsdt->Length - sizeof(*xsdt)) / 8;
    if (snapshot) {
        if (count > 128) return FALSE;
        initial_count = count;
    }
    if (count != initial_count + added) return FALSE;
    BOOLEAN lab = FALSE;
    const SDT *madt = NULL;
    const UINT8 *entries = (const UINT8 *)(xsdt + 1);
    for (UINTN i = 0; i < count; ++i) {
        UINT64 addr = 0;
        for (UINTN n = 0; n < 8; ++n) addr |= (UINT64)entries[8*i+n] << (8*n);
        const SDT *table = (const SDT *)(UINTN)addr;
        if (!valid(table)) return FALSE;
        if (i < initial_count) {
            if (equal(table, "APIC", 4)) {
                if (madt) return FALSE;
                madt = table;
            }
            if (equal(table, "FACP", 4) && equal(table->OemId, "OBTEST", 6)) {
                lab = TRUE;
                if (snapshot) partial_test = equal(&table->OemTableId, "ROLLBACK", 8);
            }
            for (UINTN n = 0; n < 3; ++n)
                if (equal(table, samples[n].payload, 4)) return FALSE;
            UINT32 actual;
            if (EFI_ERROR(st->BootServices->CalculateCrc32((VOID *)table, table->Length, &actual)))
                return FALSE;
            if (snapshot) {
                original[i] = addr;
                crc[i] = actual;
            } else if (original[i] != addr || crc[i] != actual) return FALSE;
        } else {
            UINTN n = i - initial_count;
            if (addr == (UINTN)samples[n].payload || table->Length != samples[n].length ||
                !equal(table, samples[n].payload, table->Length)) return FALSE;
        }
    }
    return lab && madt && (partial_test || compare_cpus(madt));
}

static VOID log_line(CHAR16 *line)
{
    st->ConOut->OutputString(st->ConOut, line);
}

EFI_STATUS EFIAPI EfiMain(EFI_HANDLE image, EFI_SYSTEM_TABLE *system)
{
    (void)image;
    if (!system || !system->ConOut || !system->BootServices) return EFI_INVALID_PARAMETER;
    st = system;
    log_line(L"OBVM START\r\n");
    if (!verify(TRUE, 0)) {
        log_line(L"OBVM REFUSED\r\n");
        return EFI_UNSUPPORTED;
    }
    if (!partial_test) log_line(L"OBVM TOPOLOGY\r\n");
    EFI_ACPI_TABLE_PROTOCOL *protocol = NULL;
    EFI_STATUS status = st->BootServices->LocateProtocol(&protocol_guid, NULL, (VOID **)&protocol);
    if (EFI_ERROR(status) || !protocol) {
        log_line(L"OBVM NO_PROTOCOL\r\n");
        return EFI_NOT_FOUND;
    }
    UINTN keys[3], installed = 0;
    BOOLEAN ok = TRUE;
    while (installed < 3) {
        UINTN n = installed;
        status = protocol->InstallAcpiTable(protocol, samples[n].payload, samples[n].length, &keys[n]);
        if (EFI_ERROR(status)) {
            log_line(L"OBVM INSTALL_ERROR\r\n");
            ok = FALSE;
            break;
        }
        ++installed;
        if (!verify(FALSE, installed)) {
            log_line(L"OBVM CHECK_ERROR\r\n");
            ok = FALSE;
            break;
        }
        log_line(L"OBVM VERIFIED\r\n");
        if (partial_test && installed == 2) {
            log_line(L"OBVM INTERRUPTED\r\n");
            break;
        }
    }
    while (installed) {
        --installed;
        status = protocol->UninstallAcpiTable(protocol, keys[installed]);
        if (EFI_ERROR(status) || !verify(FALSE, installed)) ok = FALSE;
    }
    if (!ok) {
        log_line(L"OBVM FAIL\r\n");
        return EFI_DEVICE_ERROR;
    }
    log_line(L"OBVM RESTORED\r\n");
    return EFI_SUCCESS;
}
