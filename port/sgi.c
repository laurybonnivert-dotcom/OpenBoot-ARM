#include "sgi.h"
#include "topology.h"

/* Calculate targets only. Never queue an interrupt or access an AIC register. */
int ob_sgi_plan(uint64_t sgi, unsigned sender, uint32_t online,
                struct ob_sgi_targets *out)
{
    if (!out) return -1;
    *out = (struct ob_sgi_targets){0};
    int src = ob_vcpu(sender);
    if (src < 0 || (online >> OB_VCPUS) || !(online & (1u << src))) return -1;

    unsigned others = (sgi >> 40) & 1;
    unsigned list = sgi & 0xffff;
    unsigned rs = (sgi >> 44) & 15;
    uint64_t cluster = ((sgi >> 8) & 0xff00) | ((sgi >> 16) & 0xff0000) |
                       ((sgi >> 16) & UINT64_C(0xff00000000));
    /* Only Aff0 0..3 exist in this profile. Reject unmodelled ranges. */
    if (!others && (rs || !list)) return -1;

    struct ob_sgi_targets plan = {.intid = (sgi >> 24) & 15};
    for (unsigned uid = 0; uid < OB_VCPUS; ++uid) {
        if (!(online & (1u << uid))) continue;
        if (others) {
            if (uid == (unsigned)src) continue;
        } else {
            uint64_t affinity;
            if (ob_guest_affinity(uid, &affinity)) return -1;
            unsigned core = affinity & 0xff;
            if ((affinity & ~UINT64_C(0xff)) != cluster || core >= 16 ||
                !(list & (1u << core))) continue;
        }
        int host = ob_host_cpu(uid);
        if (host < 0 || host >= 32) return -1;
        plan.guest_mask |= 1u << uid;
        plan.host_mask |= 1u << host;
    }
    *out = plan;
    return 0;
}
