/* Banc hôte. Les fonctions de m1n1 proviennent du fichier corrigé et vérifié. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hv_fiq_fast_path.h"

typedef unsigned long u64;
enum { MAX_CPUS = 24, OB_COMMITTED = 11 };
#define BIT(n) (1ul << (n))
static int boot_cpu_idx, hv_want_cpu = -1;
static bool hv_started_cpus[MAX_CPUS], hv_rendezvous_active;
static unsigned ob_gates[MAX_CPUS], hv_guest_quarantine_active;
static u64 hv_cpus_in_guest, silent, sent, panicked;
static int retiring = -1;
static bool quarantine;

static int smp_id(void) { return 0; }

static void smp_send_ipi(int cpu)
{
    assert(hv_rendezvous_active && hv_want_cpu == -1);
    assert(cpu != smp_id() && !(sent & BIT(cpu)));
    sent |= BIT(cpu);
    if (silent & BIT(cpu))
        return;
    if (cpu == retiring)
        hv_started_cpus[cpu] = false;
    if (quarantine)
        hv_guest_quarantine_active = 1;
    hv_cpus_in_guest &= ~BIT(cpu);
}

#define OB_STOP_SMC 0xc200ff01u
enum { T6040 = 0x6040, OB_STOP_REQUESTED = 13 };
static unsigned chip_id = T6040;
static u64 retried;
static bool late;

static void ob_stop_ipi(int cpu)
{
    assert(hv_rendezvous_active && (sent & BIT(cpu)) && !(retried & BIT(cpu)));
    assert((hv_cpus_in_guest & BIT(cpu)) && ob_gates[cpu] == OB_STOP_REQUESTED);
    retried |= BIT(cpu);
    if (late) {
        hv_started_cpus[cpu] = false;
        hv_cpus_in_guest &= ~BIT(cpu);
    }
}

/* Remplacer uniquement la réaction terminale, jamais la condition de panne. */
#define hv_panic(fmt, mask, id) do { assert((id) == 0); panicked = (mask); } while (0)
#include "wait.inc"

static bool fast_return(bool physical, bool virtual_irq)
{
    return
#include "fast.inc"
        ;
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    const char *test = argv[1];
    const int target = 13;
    hv_started_cpus[0] = hv_started_cpus[target] = true;
    ob_gates[target] = OB_COMMITTED;
    hv_cpus_in_guest = BIT(target);
    if (!strcmp(test, "bounds")) {
        assert(!hv_switch_cpu(-1) && !hv_switch_cpu(MAX_CPUS) && !hv_switch_cpu(8));
        assert(!sent && hv_want_cpu == -1);
    } else if (!strcmp(test, "pending_stop")) {
        ob_gates[target] = 13;
        assert(!hv_switch_cpu(target) && !sent && hv_want_cpu == -1);
    } else if (!strcmp(test, "busy")) {
        hv_want_cpu = 1;
        assert(!hv_switch_cpu(target) && hv_want_cpu == 1);
        hv_want_cpu = -1;
        hv_rendezvous_active = true;
        assert(!hv_switch_cpu(target) && hv_rendezvous_active && !sent);
    } else if (!strcmp(test, "empty")) {
        hv_cpus_in_guest = 0;
        assert(hv_switch_cpu(0) && !sent && hv_want_cpu == 0);
    } else if (!strcmp(test, "all")) {
        u64 expected = 0;
        for (int i = 1; i <= 13; ++i) {
            if (i == 8 || i == 9) continue;
            hv_started_cpus[i] = true;
            ob_gates[i] = OB_COMMITTED;
            expected |= BIT(i);
        }
        hv_cpus_in_guest = expected;
        assert(hv_switch_cpu(target) && hv_want_cpu == target && sent == expected);
        assert(!hv_cpus_in_guest && !hv_rendezvous_active);
    } else if (!strcmp(test, "timeout_retry")) {
        silent = BIT(target);
        assert(!hv_switch_cpu(target) && sent == silent && hv_cpus_in_guest == silent);
        assert(hv_want_cpu == -1 && !hv_rendezvous_active && hv_started_cpus[target]);
        silent = sent = 0;
        assert(hv_switch_cpu(target) && hv_want_cpu == target && !hv_cpus_in_guest);
    } else if (!strcmp(test, "other_stuck")) {
        hv_started_cpus[1] = true;
        hv_cpus_in_guest |= BIT(1);
        silent = BIT(1);
        assert(!hv_switch_cpu(target) && hv_cpus_in_guest == silent);
        assert(hv_want_cpu == -1 && !hv_rendezvous_active && hv_started_cpus[1]);
    } else if (!strcmp(test, "park")) {
        retiring = target;
        assert(!hv_switch_cpu(target) && !hv_cpus_in_guest && hv_want_cpu == -1);
    } else if (!strcmp(test, "quarantine")) {
        quarantine = true;
        assert(!hv_switch_cpu(target) && hv_rendezvous_active && hv_want_cpu == -1);
    } else if (!strcmp(test, "required")) {
        hv_rendezvous();
        assert(!hv_cpus_in_guest && !hv_rendezvous_active && sent == BIT(target));
    } else if (!strcmp(test, "required_timeout")) {
        silent = BIT(target);
        hv_rendezvous();
        assert(hv_cpus_in_guest == silent && hv_rendezvous_active && panicked == silent);
        return 0;
    } else if (!strcmp(test, "retry_stop") || !strcmp(test, "lost_stop")) {
        late = !strcmp(test, "retry_stop");
        hv_started_cpus[1] = true;
        hv_cpus_in_guest |= BIT(1);
        ob_gates[target] = OB_STOP_REQUESTED;
        silent = BIT(target);
        hv_rendezvous();
        assert(retried == silent && sent == (silent | BIT(1)));
        assert(hv_cpus_in_guest == (late ? 0 : silent));
        assert(panicked == hv_cpus_in_guest && hv_rendezvous_active == !late);
        return 0;
    } else if (!strcmp(test, "late_fiq")) {
        assert(hv_fiq_secondary_fast_eligible(target, 0, -1, false));
        assert(fast_return(false, false));
        assert(!fast_return(true, false) && !fast_return(false, true));
        hv_rendezvous_active = true;
        assert(!fast_return(false, false));
    } else {
        return 2;
    }
    assert(!panicked && !retried);
    return 0;
}
