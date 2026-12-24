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

#ifdef OB_LOAD
extern VOID ObLoad(UINTN page);
extern UINT8 ObLoadEnd[];
#ifdef OB_TIMER_LOAD
extern UINT8 ObTimerStart[], ObTimerEnd[];
#endif
#endif

#if defined(OB_TIMER_WATCH) || defined(OB_SMP_GIC)
// Le primaire ne consulte ni la commande de panne ni son accusé (+184, +192).
#define FIELD(page, offset) (*(volatile UINT64 *)(UINTN)((page) + (offset)))
#endif
#ifdef OB_TIMER_WATCH
// Le journal reste dans la page du primaire, au-delà du vecteur EL1.
// Les durées sont en ticks CNTPCT. Un délai dépassé reste visible après OFF.
#define WATCH_LOG 3072
typedef struct {
    UINT64 silent, expired, confirmed, blocked;
} TIMER_REPORT;
_Static_assert(WATCH_LOG + 11 * sizeof(TIMER_REPORT) <= 4096, "journal hors page");

#ifdef OB_FAILOVER
extern UINTN ObCheckpoint(UINTN primary);
#ifdef OB_COMMAND
#include "mu_command.h"
#endif
#else
static EFI_STATUS monitor(UINTN primary, const EFI_PHYSICAL_ADDRESS *pages,
                          const UINTN *ids, UINTN *retired, UINTN *expired)
{
    volatile TIMER_REPORT *report = (volatile TIMER_REPORT *)(primary + WATCH_LOG);
    UINT64 ticks[11], last[11], batches[11], request[11], poll[11], hz, now;
    UINT64 progress[11];
    UINTN requested = 0;
    __asm__ volatile ("mrs %0, cntfrq_el0" : "=r"(hz));
    if (hz < 10) return EFI_DEVICE_ERROR;
    for (UINTN i = 0; i < 11; ++i) {
        ticks[i] = last[i] = batches[i] = 0;
        progress[i] = request[i] = poll[i] = 0;
    }

    FIELD(primary, 128) = primary;
    UINT64 n = 0;
    do {
        for (UINTN j = 0; j < 4096; ++j)
            FIELD(primary, 128) += ++n;
        __asm__ volatile ("dmb ish" ::: "memory");
        FIELD(primary, 136) = n / 4096;
        __asm__ volatile ("isb\n\tmrs %0, cntpct_el0" : "=r"(now) :: "memory");
        for (UINTN i = 0; i < 11; ++i) {
            UINTN bit = 1U << i;
            if (*retired & bit) continue;
            if (requested & bit) {
                // Après expiration, espacer les lectures sans répéter la demande.
                UINT64 interval = (*expired & bit) ? hz / 4 : hz / 10;
                if (now - poll[i] < interval) continue;
                poll[i] = now;
                INTN state = psci(INFO64, ids[i], 0, 0);
                if (state == 1) {
                    *retired |= bit;
                    report[i].confirmed = now - request[i];
                } else if (state != 0) {
                    return EFI_DEVICE_ERROR;
                } else if (!(*expired & bit) && now - request[i] >= 2 * hz) {
                    *expired |= bit;
                    report[i].expired = now - request[i];
                }
                continue;
            }
            UINT64 count = FIELD(pages[i], 176);
            UINT64 work = FIELD(pages[i], 136);
            if (count != ticks[i]) {
                ticks[i] = count;
                last[i] = now;
            }
            BOOLEAN advancing = work > batches[i];
            if (advancing) progress[i] = now;
            batches[i] = work;
            if (count < 2 || !work || now - last[i] < 2 * hz) continue;
            // Une tranche au repos ne suffit pas à conclure au blocage.
            if (!advancing && now - progress[i] < 2 * hz) continue;
            __asm__ volatile ("dmb ishld" ::: "memory");
            if (FIELD(pages[i], 176) != count) continue;
            if (!advancing) {
                if (FIELD(pages[i], 136) != work) continue;
                report[i].blocked = now - progress[i];
            }
            report[i].silent = now - last[i];
            if (psci(0xc200ff01U, ids[i], 0, 0)) return EFI_DEVICE_ERROR;
            requested |= bit;
            request[i] = poll[i] = now;
        }
    } while (!FIELD(primary, 144));
    FIELD(primary, 160) = n;
    return requested == *retired ? EFI_SUCCESS : EFI_TIMEOUT;
}
#endif
#endif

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
#ifdef OB_LOAD
    // Le même calcul s'exécute dans les douze contextes EL1h.
    UINTN length = (UINTN)ObLoadEnd - (UINTN)ObLoad;
    if (!length || length > 128-32) return EFI_BAD_BUFFER_SIZE;
    code[1] = 0x14000007; // B page+32
    code[2] = 0xd503205f; // WFE
    code[3] = 0x17ffffff; // B .-4
    for (UINTN i = 0; i < length; ++i)
        ((volatile UINT8 *)code)[32+i] = ((const UINT8 *)ObLoad)[i];
    for (UINTN i = 128; i <= 168; i += 8)
        *(volatile UINT64 *)(UINTN)(page+i) = 0;
#endif
#ifdef OB_TIMER_LOAD
    // Le vecteur EL1h du secondaire reste dans sa page réservée.
    UINTN bytes = (UINTN)ObTimerEnd - (UINTN)ObTimerStart;
    if (bytes <= 0xa80-256 || bytes > 4096-256) return EFI_BAD_BUFFER_SIZE;
    code[1] = 0x1400003f; // B page+256
    *(volatile UINT64 *)(UINTN)(page+176) = 0;
#ifdef OB_SMP_GIC
    for (UINTN i = 184; i <= 248; i += 8)
        FIELD(page, i) = 0;
#endif
#ifdef OB_TIMER_WATCH
    if (bytes > WATCH_LOG - 256) return EFI_BAD_BUFFER_SIZE;
    // Commande de panne, dernier EOIR et suivi du CPU 0 par chaque secondaire.
    for (UINTN i = 184; i <= 248; i += 8)
        FIELD(page, i) = 0;
    for (UINTN i = 0; i < 11 * sizeof(TIMER_REPORT); i += 8)
        FIELD(page, WATCH_LOG + i) = 0;
#endif
    for (UINTN i = 0; i < bytes; ++i)
        ((volatile UINT8 *)code)[256+i] = ObTimerStart[i];
#endif
    // Unicorn ne modélise pas les caches I/D physiques.
    __asm__ volatile ("dsb ishst" ::: "memory");
    *entry = page;
    return EFI_SUCCESS;
}

EFI_STATUS ProbePsci(EFI_HANDLE image, EFI_SYSTEM_TABLE *system, EFI_SERIAL_IO_PROTOCOL *serial)
{
#ifdef OB_COMMAND
    UINTN batches;
    EFI_STATUS args = command_args(image, system, &batches);
    if (EFI_ERROR(args)) return args;
#endif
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

#if defined(OB_ACTIVE) || defined(OB_HALT) || defined(OB_LOAD)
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

#ifdef OB_LOAD
    EFI_PHYSICAL_ADDRESS primary;
    EFI_STATUS alloc = reserve_entry(system, &primary);
    if (EFI_ERROR(alloc)) return alloc;
    *(volatile UINT64 *)(UINTN)(primary+152) = 1;
#if defined(OB_TIMER_WATCH) || defined(OB_SMP_GIC)
    for (UINTN i = 0; i < 11; ++i) {
        FIELD(pages[i], 168) = primary;
#ifdef OB_SMP_GIC
        FIELD(pages[i], 192) = i+1;
#endif
    }
#else
    *(volatile UINT64 *)(UINTN)(pages[0]+168) = primary;
#endif
#endif
    volatile UINT64 *progress = (volatile UINT64 *)(UINTN)(pages[0] + 24);
    for (UINTN round = 1; round <= 8192; ++round) {
        *progress = round;
        __asm__ volatile ("dmb ish" ::: "memory");
        UINTN count = 0;
        for (UINTN i = 0; i < 11; ++i)
            count += *(volatile UINT64 *)(UINTN)(pages[i] + 16) == pages[i];
        if (count == 11) break;
    }

#ifdef OB_TIMER_WATCH
#ifdef OB_FAILOVER
#ifdef OB_COMMAND
    return run_command(serial, primary, pages, batches);
#else
    // Seul le CPU 1 décide du retour. Les autres pages restent autonomes.
    FIELD(pages[0], 232) = 1;
    UINTN owner = ObCheckpoint(primary);
    CHAR8 backup[] = "OB_MU_SHELL_CPU1\r\n";
    CHAR8 normal[] = "OB_MU_SHELL_CPU0\r\n";
    if ((owner != 1 && owner != 2) || FIELD(primary, 144) != owner)
        return EFI_DEVICE_ERROR;
    UINTN len = sizeof(backup)-1;
    return serial->Write(serial, &len, owner == 2 ? backup : normal);
#endif
#else
    UINTN retired = 0, expired = 0;
    EFI_STATUS result = monitor(primary, pages, ids, &retired, &expired);
    if (result == EFI_TIMEOUT) {
        CHAR8 unresolved[] = "OB_MU_TIMER_UNCONFIRMED\r\n";
        UINTN len = sizeof(unresolved)-1;
        EFI_STATUS rc = serial->Write(serial, &len, unresolved);
        return EFI_ERROR(rc) ? rc : EFI_TIMEOUT;
    }
    if (EFI_ERROR(result)) return result;
#endif
#elif defined(OB_LOAD)
    ObLoad(primary);
#endif
#ifndef OB_FAILOVER
    UINTN offline = 0, silent = 0, waiting = 0;
    for (UINTN i = 0; i < 11; ++i) {
        INTN state = psci(INFO64, ids[i], 0, 0);
        __asm__ volatile ("dmb ishld" ::: "memory");
        UINT64 ack = *(volatile UINT64 *)(UINTN)(pages[i] + 16);
        // ON peut être publié entre la consultation et la lecture de la page.
        if (state == 2 && ack == pages[i]) state = psci(INFO64, ids[i], 0, 0);
#ifdef OB_TIMER_WATCH
        if (ack != pages[i] || state != !!(retired & (1U << i))) return EFI_DEVICE_ERROR;
        if (state == 1) continue;
#else
        if (ack && (ack != pages[i] || state != 0)) return EFI_DEVICE_ERROR;
#endif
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
#ifdef OB_HALT
    // Extension du banc. Le retour de la commande ne confirme jamais le retrait.
    if (silent || waiting) {
        UINTN i = 0;
        while (!(failed & (1U << i))) ++i;
        if (psci(0xc200ff01U, ids[i], 0, 0)) return EFI_DEVICE_ERROR;
        CHAR8 stopped[] = "OB_MU_STOPPED\r\n";
        CHAR8 unresolved[] = "OB_MU_UNCONFIRMED\r\n";
        for (UINTN poll = 0; poll < POLLS; ++poll) {
            INTN state = psci(INFO64, ids[i], 0, 0);
            if (state < 0 || state > 2) return EFI_DEVICE_ERROR;
            if (state == 1) {
                UINTN len = sizeof(stopped)-1;
                EFI_STATUS rc = serial->Write(serial, &len, stopped);
                return EFI_ERROR(rc) ? rc : EFI_TIMEOUT;
            }
        }
        UINTN len = sizeof(unresolved)-1;
        EFI_STATUS rc = serial->Write(serial, &len, unresolved);
        return EFI_ERROR(rc) ? rc : EFI_TIMEOUT;
    }
#endif
    CHAR8 *message = ready;
    UINTN size = sizeof(ready)-1;
#ifdef OB_TIMER_WATCH
    CHAR8 stopped[] = "OB_MU_TIMER_RETIRED\r\n";
    CHAR8 late[] = "OB_MU_TIMER_LATE\r\n";
    if (expired) {
        message = late;
        size = sizeof(late)-1;
    } else if (retired) {
        message = stopped;
        size = sizeof(stopped)-1;
    }
#endif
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
#endif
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
