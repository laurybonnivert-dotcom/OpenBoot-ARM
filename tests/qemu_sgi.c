/* QEMU virt only. Poll first, then switch to vector-driven delivery. */
#include "qemu_irq.h"
#include "sgi.h"
#include "topology.h"

#define GICD_CTLR REG32(0x08000000)
#define SPURIOUS 1023U
#define ONLINE ((1U << OB_VCPUS) - 1)

static unsigned round_id;
static struct {
    unsigned done, received;
} result[OB_VCPUS];

void sgi_init(unsigned uid)
{
    uintptr_t base = GICR(uid);
    if (!uid) GICD_CTLR = (1U << 4) | (1U << 1); /* ARE, group 1 */
    REG32(base + 0x14) = 0; /* Clear ProcessorSleep. */
    while (REG32(base + 0x14) & 4) __asm__ volatile ("yield");
    REG32(base + 0x10080) = BOTH; /* IGROUPR0 */
    REG32(base + 0x10400) = 0x80000000; /* INTID 3 priority */
#ifdef OB_IRQ_REVERSE_PRIORITY
    REG32(base + 0x10404) = 0xc0; /* Negative control, INTID 4 below 3. */
#else
    REG32(base + 0x10404) = 0x20;
#endif
    REG32(base + 0x10100) = BOTH; /* ISENABLER0 */
    __asm__ volatile ("dsb sy\n"
                      "msr ICC_SRE_EL1, %0\n isb\n"
                      "msr ICC_CTLR_EL1, xzr\n" /* EOI also deactivates */
                      "msr ICC_PMR_EL1, %1\n"
                      "msr ICC_IGRPEN1_EL1, %0\n isb"
                      :: "r"(1UL), "r"(255UL) : "memory");
}

static unsigned take(unsigned uid)
{
    uint64_t iar, after;
    uintptr_t active = GICR(uid) + 0x10300;
    __asm__ volatile ("mrs %0, ICC_IAR1_EL1\n dsb sy" : "=r"(iar) :: "memory");
    if (iar == SPURIOUS) return 0;
    if (iar != INTID || !(REG32(active) & SGI_BIT)) return 2;
    __asm__ volatile ("msr ICC_EOIR1_EL1, %1\n isb\n dsb sy\n"
                      "mrs %0, ICC_IAR1_EL1" : "=r"(after) : "r"(iar) : "memory");
    return (after == SPURIOUS && !(REG32(active) & SGI_BIT)) ? 1 : 2;
}

/* CPU 0 publishes the command before round_id. A secondary sends all
 * requests with IRQs masked, then releases every participant via sent. */
static struct {
    unsigned sender;
    uint64_t targets;
    int pair, failed;
    struct ob_sgi_targets plan;
} command;
static unsigned sent;

static unsigned participate(unsigned uid, unsigned round)
{
    if (!command.sender) return take(uid);
    if (uid == command.sender) {
        uint64_t request = command.targets | (INTID << 24);
        command.failed = ob_sgi_plan(request, ob_host_cpu(uid), ONLINE, &command.plan);
        if (!command.failed) {
            uint64_t irm = request & (UINT64_C(1) << 40);
            uint64_t dest = irm ? irm : command.plan.guest_mask;
            send_sgi((INTID << 24) | dest);
            if (command.pair) send_sgi((HIGH_ID << 24) | dest);
        }
        STORE(&sent, round);
    }
    while (LOAD(&sent) != round) __asm__ volatile ("yield");
    return command.failed ? UINT32_MAX : irq_drain(uid);
}

void sgi_receiver(unsigned uid)
{
    for (unsigned round = 1; ; ++round) {
        while (LOAD(&round_id) != round) __asm__ volatile ("yield");
        result[uid].received = participate(uid, round);
        STORE(&result[uid].done, round);
    }
}

/* Send the translated list, or exercise the GIC's own broadcast mode.
 * Every vCPU samples IAR, including the sender and all non-targets. */
int sgi_round(unsigned round, uint64_t request, unsigned *guests,
              unsigned *hosts, unsigned *received)
{
    struct ob_sgi_targets plan;
    if (ob_sgi_plan(request, ob_host_cpu(0), ONLINE, &plan) || plan.intid != INTID)
        return -1;
    *guests = plan.guest_mask;
    *hosts = plan.host_mask;
    *received = 0;
    uint64_t irm = request & (UINT64_C(1) << 40);
    uint64_t wire = (plan.intid << 24) | (irm ? irm : plan.guest_mask);
#ifdef OB_SGI_WRONG_TARGET
    /* Fault injection in the negative-control ELF only. */
    if (round == 3) wire = (plan.intid << 24) | plan.host_mask;
#endif
    send_sgi(wire);
    STORE(&round_id, round);
    result[0].received = take(0);
    for (unsigned uid = 0; uid < OB_VCPUS; ++uid) {
        while (uid && LOAD(&result[uid].done) != round) __asm__ volatile ("yield");
        if (result[uid].received > 1) return -1;
        *received |= result[uid].received << uid;
    }
    return 0;
}

int irq_round(unsigned round, unsigned sender, uint64_t targets, int pair,
              unsigned *guests, unsigned *hosts, unsigned *trace)
{
    if (!sender || sender >= OB_VCPUS) return -1;
    command.sender = sender;
    command.targets = targets;
    command.pair = pair;
    STORE(&round_id, round);
    result[0].received = participate(0, round);
    *guests = command.plan.guest_mask;
    *hosts = command.plan.host_mask;
    *trace = 0;
    for (unsigned uid = 0; uid < OB_VCPUS; ++uid) {
        while (uid && LOAD(&result[uid].done) != round) __asm__ volatile ("yield");
        unsigned seen = result[uid].received;
        if (seen == UINT32_MAX || !!seen != !!(*guests & (1U << uid))) return -1;
        if (!seen) continue;
        if (*trace && *trace != seen) return -1;
        *trace = seen;
    }
    return 0;
}
