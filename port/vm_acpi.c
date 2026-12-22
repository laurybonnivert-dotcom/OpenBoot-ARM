/* QEMU-only ACPI publication test. No disk, network or variable services. */
#include <Uefi.h>
#include <PiDxe.h>
#include <Guid/Acpi.h>
#include <IndustryStandard/Acpi63.h>
#include <Protocol/AcpiTable.h>
#include <Protocol/MpService.h>
#include <Protocol/Rng.h>
#include <Protocol/Tcg2Protocol.h>
#include "samples.h"
#include "affinity.h"
#include "irouter.h"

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

/* Resolve every VM target by ACPI UID, including the non-contiguous CPU slots
 * in the J614sAP fixture. No interrupt is dispatched. */
static BOOLEAN compare_cpus(const SDT *madt, const UINT8 *lab, UINTN size)
{
    struct ob_affinity_map map;
    if (ob_affinity_init(&map, (const UINT8 *)madt, madt->Length, lab, size))
        return FALSE;
    UINT32 differences = 0;
    for (int uid = 0; uid < OB_VCPUS; ++uid) {
        uint64_t model, back;
        struct ob_spi_target target;
        if (map.vm[uid] != (uint64_t)uid ||
            ob_translate(&map, OB_VM, map.vm[uid], 0xfff, &model) != uid ||
            ob_translate(&map, OB_LAB, model, 0xfff, &back) != uid ||
            back != map.vm[uid]) return FALSE;
        if (model != back) differences |= 1U << uid;
        if (ob_irouter_plan(0x6100, 8, model, 0xfff, &target) != OB_ROUTE_OK ||
            target.guest_uid != (unsigned)uid || ob_vcpu(target.host_cpu) != uid)
            return FALSE;
    }
    return differences == 0xff0;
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
    const UINT8 *model = samples[0].payload;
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
            if (n == 0) model = (const UINT8 *)table;
            if (addr == (UINTN)samples[n].payload || table->Length != samples[n].length ||
                !equal(table, samples[n].payload, table->Length)) return FALSE;
        }
    }
    return lab && madt && (partial_test || compare_cpus(madt, model, samples[0].length));
}

static VOID log_line(CHAR16 *line)
{
    st->ConOut->OutputString(st->ConOut, line);
}

/* Observe only the interfaces offered to this application in the marked VM. */
static VOID services(VOID)
{
    EFI_GUID rng_id = EFI_RNG_PROTOCOL_GUID;
    EFI_GUID mp_id = EFI_MP_SERVICES_PROTOCOL_GUID;
    EFI_GUID tcg_id = EFI_TCG2_PROTOCOL_GUID;
    EFI_RNG_PROTOCOL *rng = NULL;
    EFI_MP_SERVICES_PROTOCOL *mp = NULL;
    EFI_TCG2_PROTOCOL *tcg = NULL;
    EFI_BOOT_SERVICES *bs = st->BootServices;
    EFI_STATUS status = bs->LocateProtocol(&rng_id, NULL, (VOID **)&rng);
    if (status == EFI_NOT_FOUND) log_line(L"OBDIAG RNG_ABSENT\r\n");
    else if (EFI_ERROR(status) || !rng) log_line(L"OBDIAG RNG_ERROR\r\n");
    else {
        UINT8 bytes[32];
        status = rng->GetRNG(rng, NULL, sizeof(bytes), bytes);
        bs->SetMem(bytes, sizeof(bytes), 0);
        log_line(EFI_ERROR(status) ? L"OBDIAG RNG_ERROR\r\n" : L"OBDIAG RNG_OK\r\n");
    }
    status = bs->LocateProtocol(&tcg_id, NULL, (VOID **)&tcg);
    if (status == EFI_NOT_FOUND) log_line(L"OBDIAG TCG_ABSENT\r\n");
    else if (EFI_ERROR(status) || !tcg) log_line(L"OBDIAG TCG_ERROR\r\n");
    else {
        EFI_TCG2_BOOT_SERVICE_CAPABILITY caps;
        bs->SetMem(&caps, sizeof(caps), 0);
        caps.Size = sizeof(caps);
        status = tcg->GetCapability(tcg, &caps);
        if (EFI_ERROR(status)) log_line(L"OBDIAG TCG_ERROR\r\n");
        else log_line(caps.TPMPresentFlag ? L"OBDIAG TPM_PRESENT\r\n" : L"OBDIAG TPM_ABSENT\r\n");
    }
    status = bs->LocateProtocol(&mp_id, NULL, (VOID **)&mp);
    if (status == EFI_NOT_FOUND) log_line(L"OBDIAG MP_ABSENT\r\n");
    else if (EFI_ERROR(status) || !mp) log_line(L"OBDIAG MP_ERROR\r\n");
    else {
        UINTN total, enabled;
        status = mp->GetNumberOfProcessors(mp, &total, &enabled);
        log_line(!EFI_ERROR(status) && total == (partial_test ? 2 : 12) && enabled == total ?
                 L"OBDIAG MP_OK\r\n" : L"OBDIAG MP_ERROR\r\n");
    }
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
    services();
    if (!partial_test) log_line(L"OBVM TRANSLATED\r\n");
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
