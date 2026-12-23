/* Exécuter les atomiques du profil sur l'hôte. Seul l'envoi SMP est remplacé. */
#include <assert.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include "smp_gate.h"

typedef uint32_t u32;
typedef uint64_t u64;
typedef unsigned affinity_info_state_t;
enum { MAX_CPUS = 24, CALLERS = 11, TARGET = 13, AFFINITY_STATE_ON = 0,
       AFFINITY_STATE_OFF = 1, AFFINITY_STATE_ON_PENDING = 2,
       PSCI_STATUS_NOT_SUPPORTED = -1, PSCI_STATUS_INVALID_PARAMETERS = -2,
       PSCI_STATUS_OPERATION_DENIED = -3, PSCI_STATUS_ALREADY_ON = -4,
       PSCI_STATUS_ON_PENDING = -5, PSCI_STATUS_INVALID_ADDRESS = -9,
       PSCI_STATUS_SUCCESS = 0, PSCI_VERSION = 0x10001 };
#define BIT(n) (UINT64_C(1) << (n))
#define SMC_64_FUNCTION BIT(30)
#define PSCI_GET_VERSION_FUNCTION_ID 0x84000000u
#define PSCI_FEATURES_FUNCTION_ID 0x8400000au
#define PSCI_AFFINITY_INFO_ARM32_FUNCTION_ID 0x84000004u
#define PSCI_AFFINITY_INFO_ARM64_FUNCTION_ID 0xc4000004u
#define OB_CODE
static unsigned hv_guest_quarantine_active, ob_gates[MAX_CPUS], launches;
static int boot_cpu_idx;
static struct { affinity_info_state_t affinity_state; } psci_cpu_data_array[12];
static int result[CALLERS];
static u64 published[2];
static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t ready = PTHREAD_COND_INITIALIZER;
static unsigned arrived;

static bool smp_is_alive(int slot)
{
    assert(slot == TARGET);
    /* Tous les appelants ont lu OFF avant de disputer la même réservation. */
    assert(!pthread_mutex_lock(&mutex));
    if (++arrived == CALLERS)
        assert(!pthread_cond_broadcast(&ready));
    while (arrived < CALLERS)
        assert(!pthread_cond_wait(&ready, &mutex));
    assert(!pthread_mutex_unlock(&mutex));
    return true;
}

static int ob_host_cpu(int cpu) { assert(cpu == 11); return TARGET; }
static int ob_psci_target(u64 affinity) { return affinity == 0x10203 ? 11 : -1; }
static bool ob_psci_supported(u64 id) { return id == 0x84000003 || id == 0xc4000003; }

static int ob_start_checked(int slot, void *entry, u64 regs[4])
{
    assert(slot == TARGET);
    assert(__atomic_fetch_add(&launches, 1, __ATOMIC_RELAXED) == 0);
    published[0] = (uintptr_t)entry;
    published[1] = regs[0];
    assert(ob_move(&ob_gates[slot], OB_PREPARE, OB_OFFER));
    return PSCI_STATUS_SUCCESS;
}

#include "parallel.inc"

static void *send_on(void *opaque)
{
    uintptr_t n = (uintptr_t)opaque;
    u64 regs[] = {n & 1 ? 0x84000003 : 0xc4000003, 0x10203, 0x200000+4*n, 64+n};
    result[n] = ob_psci_request(regs);
    return NULL;
}

int main(void)
{
    pthread_t workers[CALLERS];
    for (unsigned round = 0; round < 32; ++round) {
        psci_cpu_data_array[11].affinity_state = AFFINITY_STATE_OFF;
        ob_gates[TARGET] = OB_FREE;
        arrived = launches = 0;
        for (uintptr_t n = 0; n < CALLERS; ++n)
            assert(!pthread_create(&workers[n], NULL, send_on, (void *)n));
        for (unsigned n = 0; n < CALLERS; ++n)
            assert(!pthread_join(workers[n], NULL));
        assert(launches == 1 && ob_gates[TARGET] == OB_OFFER);
        assert(psci_cpu_data_array[11].affinity_state == AFFINITY_STATE_ON_PENDING);
        unsigned winners = 0;
        for (unsigned n = 0; n < CALLERS; ++n) {
            if (result[n] == PSCI_STATUS_SUCCESS) {
                ++winners;
                assert(published[0] == 0x200000+4*n && published[1] == 64+n);
            } else {
                assert(result[n] == PSCI_STATUS_ON_PENDING);
            }
        }
        assert(winners == 1);
    }
}
