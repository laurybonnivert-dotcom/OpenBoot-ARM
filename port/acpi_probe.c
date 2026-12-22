/* Emulator-only UEFI application. No EFI services or device access.
 * Accept pointers exclusively in the synthetic, read-only table arena. */
#include <Uefi.h>
#include <Guid/Acpi.h>
#include <IndustryStandard/Acpi63.h>

#define ARENA 0x100000000ULL
#define LIMIT (ARENA + 0x10000)
typedef EFI_ACPI_DESCRIPTION_HEADER SDT;

static BOOLEAN inside(UINT64 address, UINTN size)
{
    return address >= ARENA && address < LIMIT && size <= LIMIT - address;
}

static BOOLEAN checksum(const VOID *ptr, UINTN length)
{
    const UINT8 *bytes = ptr;
    UINT8 sum = 0;
    for (UINTN i = 0; i < length; ++i) sum += bytes[i];
    return sum == 0;
}

static BOOLEAN valid(const SDT *table)
{
    return inside((UINTN)table, sizeof(*table)) && table->Length >= sizeof(*table) &&
           inside((UINTN)table, table->Length) && checksum(table, table->Length);
}

static BOOLEAN matches(const EFI_GUID *guid)
{
    const EFI_GUID acpi = EFI_ACPI_20_TABLE_GUID;
    const UINT8 *expected = (const UINT8 *)&acpi;
    for (UINTN i = 0; i < sizeof(acpi); ++i)
        if (((const UINT8 *)guid)[i] != expected[i]) return FALSE;
    return TRUE;
}

static EFI_STATUS check_madt(const SDT *table)
{
    const UINT8 *data = (const UINT8 *)table;
    UINT32 seen = 0;
    BOOLEAN redist = FALSE, dist = FALSE;
    for (UINTN pos = 44; pos < table->Length; ) {
        UINTN left = table->Length - pos;
        const UINT8 *entry = data + pos;
        if (left < 2 || entry[1] < 2 || entry[1] > left) return EFI_COMPROMISED_DATA;
        if (entry[0] == 11) {
            const EFI_ACPI_6_3_GIC_STRUCTURE *cpu = (const VOID *)entry;
            if (entry[1] != sizeof(*cpu)) return EFI_COMPROMISED_DATA;
            UINT32 uid = cpu->AcpiProcessorUid;
            if (uid >= 12 || (seen & (1U << uid)) || !(cpu->Flags & 1) ||
                cpu->CPUInterfaceNumber != uid) return EFI_INCOMPATIBLE_VERSION;
            UINT64 expected = ((UINT64)(uid >= 4) << 16) | ((uid / 4) << 8) | (uid % 4);
            if (cpu->MPIDR != expected) return EFI_INCOMPATIBLE_VERSION;
            seen |= 1U << uid;
        } else if (entry[0] == 12) {
            const EFI_ACPI_6_3_GIC_DISTRIBUTOR_STRUCTURE *gic = (const VOID *)entry;
            if (dist || entry[1] != sizeof(*gic) || gic->GicVersion != 3 ||
                gic->PhysicalBaseAddress != 0x5000000000ULL) return EFI_INCOMPATIBLE_VERSION;
            dist = TRUE;
        } else if (entry[0] == 14) {
            const EFI_ACPI_6_3_GICR_STRUCTURE *gic = (const VOID *)entry;
            if (redist || entry[1] != sizeof(*gic) ||
                gic->DiscoveryRangeBaseAddress != 0x5100000000ULL ||
                gic->DiscoveryRangeLength != 12 * 0x20000) return EFI_INCOMPATIBLE_VERSION;
            redist = TRUE;
        }
        pos += entry[1];
    }
    return seen == 0xfff && dist && redist ? EFI_SUCCESS : EFI_INCOMPATIBLE_VERSION;
}

EFI_STATUS EFIAPI EfiMain(EFI_HANDLE image, EFI_SYSTEM_TABLE *system)
{
    (void)image;
    if (!inside((UINTN)system, sizeof(*system)) || system->Hdr.Signature != EFI_SYSTEM_TABLE_SIGNATURE)
        return EFI_INVALID_PARAMETER;
    UINTN count = system->NumberOfTableEntries;
    const EFI_CONFIGURATION_TABLE *config = system->ConfigurationTable;
    if (count > 32 || !inside((UINTN)config, count * sizeof(*config)))
        return EFI_COMPROMISED_DATA;
    const EFI_ACPI_6_3_ROOT_SYSTEM_DESCRIPTION_POINTER *root = NULL;
    for (UINTN i = 0; i < count; ++i) {
        if (!matches(&config[i].VendorGuid)) continue;
        if (root || !inside((UINTN)config[i].VendorTable, sizeof(*root)))
            return EFI_COMPROMISED_DATA;
        root = config[i].VendorTable;
    }
    if (!root) return EFI_NOT_FOUND;
    if (root->Signature != SIGNATURE_64('R','S','D',' ','P','T','R',' ') ||
        root->Revision != 2 || root->Length != sizeof(*root) ||
        !checksum(root, 20) || !checksum(root, sizeof(*root))) return EFI_CRC_ERROR;
    const SDT *xsdt = (const SDT *)(UINTN)root->XsdtAddress;
    if (!valid(xsdt) || xsdt->Signature != SIGNATURE_32('X','S','D','T') ||
        (xsdt->Length - sizeof(*xsdt)) % 8) return EFI_COMPROMISED_DATA;
    UINT32 found = 0;
    for (UINTN pos = sizeof(*xsdt); pos < xsdt->Length; pos += 8) {
        UINT64 addr = 0;
        for (UINTN i = 0; i < 8; ++i)
            addr |= (UINT64)((const UINT8 *)xsdt)[pos + i] << (8 * i);
        const SDT *table = (const SDT *)(UINTN)addr;
        if (!valid(table)) return EFI_COMPROMISED_DATA;
        UINT32 flag = 0;
        if (table->Signature == SIGNATURE_32('A','P','I','C')) {
            EFI_STATUS status = check_madt(table);
            if (EFI_ERROR(status)) return status;
            flag = 1;
        }
        if (table->Signature == SIGNATURE_32('P','P','T','T')) flag = 2;
        if (table->Signature == SIGNATURE_32('G','T','D','T')) flag = 4;
        if (found & flag) return EFI_COMPROMISED_DATA;
        found |= flag;
    }
    return found == 7 ? EFI_SUCCESS : EFI_NOT_FOUND;
}
