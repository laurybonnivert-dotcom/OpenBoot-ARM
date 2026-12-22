/* Standalone QEMU virt test at EL1. All addresses belong to the emulator. */
#include "topology.h"

#define CPU_ON64 0xc4000003U
#define AFFINITY_INFO64 0xc4000004U
#define AFF_MASK UINT64_C(0xff00ffffff)

extern void secondary(void);
extern long psci(uint64_t fn, uint64_t target, uint64_t entry, uint64_t context);

struct slot {
    uint64_t observed;
    uint64_t model;
    int host;
    unsigned ready;
};
static struct slot slots[OB_VCPUS];

static void serial(const char *text)
{
    volatile uint32_t *uart = (volatile uint32_t *)0x09000000;
    while (*text) *uart = *text++;
}

static void hex(unsigned value)
{
    const char digits[] = "0123456789abcdef";
    char line[5] = {0};
    for (unsigned i = 0; i < 4; ++i) line[3-i] = digits[(value >> (4*i)) & 15];
    serial(line);
}

static void record(unsigned uid, uint64_t mpidr)
{
    struct slot *s = &slots[uid];
    s->observed = mpidr & AFF_MASK;
    s->host = ob_host_cpu(uid);
    if (ob_guest_affinity(uid, &s->model)) return;
    __atomic_store_n(&s->ready, 1, __ATOMIC_RELEASE);
}

static int checked(unsigned uid)
{
    const struct slot *s = &slots[uid];
    if (!__atomic_load_n(&s->ready, __ATOMIC_ACQUIRE)) return 0;
    return s->observed == uid && ob_vcpu(s->host) == (int)uid &&
           psci(AFFINITY_INFO64, uid, 0, 0) == 0;
}

void run_cpu(unsigned uid, uint64_t mpidr)
{
    record(uid, mpidr);
    if (uid != 0) return;
    serial("SMP START\n");
    if (!checked(0)) { serial("SMP BOOT_ERROR\n"); return; }
    for (unsigned id = 1; id < OB_VCPUS; ++id) {
        long state = psci(AFFINITY_INFO64, id, 0, 0);
        if (state == -2 && id == 11) { serial("SMP MISSING_LAST\n"); return; }
        if (state != 1) { serial("SMP STATE_ERROR\n"); return; }
        if (psci(CPU_ON64, id, (uint64_t)secondary, id)) {
            serial("SMP START_ERROR\n");
            return;
        }
    }
    for (unsigned id = 0; id < OB_VCPUS; ++id) {
        /* Host runner also enforces a wall-clock bound if a vCPU never reports. */
        while (!__atomic_load_n(&slots[id].ready, __ATOMIC_ACQUIRE))
            __asm__ volatile ("yield");
        if (!checked(id)) { serial("SMP CORE_ERROR\n"); return; }
        serial("CPU ");
        hex(id); serial(" "); hex((unsigned)slots[id].observed);
        serial(" "); hex((unsigned)(slots[id].model >> 16)); hex((unsigned)slots[id].model);
        serial(" "); hex((unsigned)slots[id].host); serial("\n");
    }
    serial("SMP COMPLETE\n");
}
