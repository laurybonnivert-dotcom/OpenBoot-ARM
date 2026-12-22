/* Cinq émetteurs et cinq cibles en parallèle sur virt, sans périphérique hôte.
 * Le firmware PSCI de QEMU démarre les vCPU. Les fonctions de lancement
 * et d'arbitrage ci-dessous proviennent ensuite du profil m1n1 t6040-smp. */
#include <stdbool.h>
#include "topology.h"
#include "qemu_irq.h"

typedef uint64_t u64;
#define MAX_CPUS 24
#define BIT(n) (1ULL << (n))
#define sysop(op) __asm__ volatile(op ::: "memory")
#define memcpy __builtin_memcpy
#define PSCI_STATUS_SUCCESS 0
#define PSCI_STATUS_OPERATION_DENIED (-3)
#define PSCI_STATUS_INTERNAL_FAILURE (-6)
#define PSCI_STATUS_INVALID_ADDRESS (-9)

extern long psci(u64, u64, u64, u64);
extern void secondary(void);
static struct spin_table { u64 mpidr, flag, target, args[4], retval; } spin_table[MAX_CPUS];
static struct hv_secondary_launch_context { void *entry; u64 regs[4]; } secondary_launch[MAX_CPUS];
static u64 hv_secondary_info, hv_cpus_in_guest = 1;
static bool hv_started_cpus[MAX_CPUS], hv_guest_quarantine_active;
static const int boot_cpu_idx = 0;
static unsigned arrived, offered, dispatched, completed, admitted, failed, rejected;
static unsigned machine_ready, phase[MAX_CPUS];
static int result[MAX_CPUS];

static int smp_id(void)
{
    u64 id;
    __asm__ volatile ("mrs %0, mpidr_el1" : "=r"(id));
    return ob_host_cpu(id & 255);
}

static bool smp_is_alive(int slot) { return LOAD(&spin_table[slot].flag) != 0; }
static void mark(unsigned *bits, int slot) { __atomic_fetch_or(bits, BIT(slot), __ATOMIC_ACQ_REL); }
static void wait_for(unsigned *word, unsigned value)
{
    while (LOAD(word) != value) sysop("yield");
}

#define TARGETS 0x3c80u /* emplacements 7, 10, 11, 12, 13 */
static void mmu_setup(void) {}
static void hv_init_secondary(void) {}
static void hv_enter_secondary(void) {}

/* Personne ne consomme l'entrée avant la publication des cinq demandes. */
static void smp_send_ipi(int slot)
{
    if (LOAD(&spin_table[slot].target) == (u64)hv_enter_secondary) {
        mark(&offered, slot);
        wait_for(&offered, TARGETS);
    }
}
static bool ob_psci_ready(void) { mark(&admitted, smp_id()); return true; }
void ob_psci_offline(int cpu) { mark(&failed, cpu); }

#include "smp_send.h"
#include "smp_start.h"

unsigned ob_prepare_mmu(int cpu) { return ob_send(cpu, mmu_setup, 0, OB_MMU_ACK); }

static void receiver(int slot)
{
    struct spin_table *box = &spin_table[slot];
    const u64 targets[] = {(u64)mmu_setup, (u64)hv_init_secondary, (u64)hv_enter_secondary};
    const u64 args[] = {0, (u64)&hv_secondary_info, (u64)&secondary_launch[slot]};
    for (unsigned step = 0; step < 3; ++step) {
        u64 address;
        while (!(address = LOAD(&box->target))) sysop("yield");
        if (address != targets[step] || box->args[0] != args[step] ||
            box->args[1] || box->args[2] || box->args[3]) return;
        if (step == 2) {
            wait_for(&offered, TARGETS);
#ifdef OB_LATE
            if (slot == 13) wait_for(&failed, BIT(13));
#endif
        }
        __atomic_add_fetch(&box->flag, 1, __ATOMIC_RELEASE);
        phase[slot]++;
        if (step != 2) {
            STORE(&box->target, 0);
            continue;
        }
        const struct hv_secondary_launch_context *ctx = &secondary_launch[slot];
        if ((u64)ctx->entry != 0x850000000ULL+slot*4096 ||
            ctx->regs[0] != BIT(40)+(unsigned)slot || ctx->regs[1] || ctx->regs[2] || ctx->regs[3])
            return;
        if (!ob_enter_checked()) mark(&rejected, slot);
    }
    mark(&completed, slot);
}

static void serial(const char *s)
{
    while (*s) *(volatile uint32_t *)0x09000000 = *s++;
}

void irq_handler(unsigned uid) { (void)uid; }

void run_cpu(unsigned uid, u64 mpidr)
{
    if ((mpidr & 255) != uid || uid >= 12) return;
    if (uid) {
        int slot = smp_id();
        if (uid >= 7) STORE(&spin_table[slot].flag, 1);
        mark(&arrived, uid);
        wait_for(&machine_ready, 1);
        if (uid >= 7) {
            receiver(slot);
        } else if (uid <= 5) {
            int target = ob_host_cpu(uid+6);
            u64 regs[4] = {BIT(40)+(unsigned)target};
            if (!ob_available(target)) return;
            result[target] = ob_start_checked(target, (void *)(0x850000000ULL+target*4096), regs);
            mark(&dispatched, target);
        }
        return;
    }
    serial("SMP START\n");
    for (unsigned i = 1; i < 12; ++i)
        if (psci(0xc4000003U, i, (u64)secondary, i)) return;
    wait_for(&arrived, 0xffe);
    STORE(&machine_ready, 1);
    wait_for(&completed, TARGETS);
    wait_for(&dispatched, TARGETS);
#ifdef OB_LATE
    const unsigned lost = BIT(13);
#else
    const unsigned lost = 0;
#endif
    const unsigned online = TARGETS & ~lost;
    if (LOAD(&admitted) != online || LOAD(&failed) != lost || LOAD(&rejected) != lost ||
        LOAD(&hv_cpus_in_guest) != (online | 1)) return;
    for (unsigned i = 7; i < 12; ++i) {
        int slot = ob_host_cpu(i);
        bool stuck = lost & BIT(slot);
        if (phase[slot] != 3 || LOAD(&hv_started_cpus[slot]) == stuck ||
            result[slot] != (stuck ? -6 : 0) || ob_available(slot) ||
            LOAD(&ob_gates[slot]) != (stuck ? OB_ENTER_ACK : OB_ADMITTED)) return;
    }
    serial(lost ? "SMP FOUR_OK ONE_ISOLATED\n" : "SMP FIVE_OK\n");
}
