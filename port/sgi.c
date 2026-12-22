#include "sgi.h"
#include "topology.h"
#include "hv_sgi_target.h"

/* J614sAP guest affinity and online filtering around the reviewed m1n1 decoder.
 * Only build in the offline test lab. No physical IPI is sent here. */
int ob_sgi_plan(uint64_t sgi, unsigned sender, uint32_t online,
                struct ob_sgi_targets *out)
{
    if (!out) return -1;
    *out = (struct ob_sgi_targets){0};
    int src = ob_vcpu(sender);
    if (src < 0 || (online >> OB_VCPUS) || !(online & (1u << src))) return -1;

    uint64_t mpidrs[OB_VCPUS];
    for (unsigned uid = 0; uid < OB_VCPUS; ++uid)
        if (ob_guest_affinity(uid, &mpidrs[uid])) return -1;

    struct ob_sgi_targets plan = {.intid = (sgi >> 24) & 15};
    if (!hv_sgi1r_targets(sgi, mpidrs, OB_VCPUS, src, &plan.guest_mask)) return -1;
    plan.guest_mask &= online;
    for (unsigned uid = 0; uid < OB_VCPUS; ++uid) {
        if (!(plan.guest_mask & (1u << uid))) continue;
        int host = ob_host_cpu(uid);
        if (host < 0 || host >= 32) return -1;
        plan.host_mask |= 1u << host;
    }
    *out = plan;
    return 0;
}
