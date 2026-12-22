#ifndef OB_SGI_H
#define OB_SGI_H
#include <stdint.h>

struct ob_sgi_targets {
    uint32_t guest_mask;
    uint32_t host_mask;
    uint32_t intid;
};

/* Offline J614sAP model. online is indexed by guest UID, sender by host cpu-id. */
int ob_sgi_plan(uint64_t sgi, unsigned sender, uint32_t online,
                struct ob_sgi_targets *out);
#endif
