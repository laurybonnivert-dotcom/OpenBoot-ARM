#include <stdint.h>
#include "sgi.h"

/* Stand-in for the hypervisor's per-CPU storage and acknowledgement callback.
 * Only emulated RAM is used. No physical delivery or register access. */
int ob_queue_sgi(uint32_t *pending, uint64_t sgi, unsigned sender, uint32_t online)
{
    struct ob_sgi_targets plan;
    if (!pending || ob_sgi_plan(sgi, sender, online, &plan)) return -1;
    uint32_t targets = plan.host_mask;
    while (targets) {
        unsigned host = __builtin_ctz(targets);
        __atomic_fetch_or(&pending[host], 1u << plan.intid, __ATOMIC_RELEASE);
        targets &= targets - 1;
    }
    return 0;
}

struct ack_context {
    uint32_t *pending;
    uint32_t inject;
    uint32_t calls;
};

void ob_fake_ack(struct ack_context *ctx)
{
    ctx->calls++;
    __atomic_fetch_or(ctx->pending, ctx->inject, __ATOMIC_RELEASE);
}
