#ifndef OB_IROUTER_H
#define OB_IROUTER_H
#include <stdint.h>

struct ob_spi_target {
    uint32_t intid;
    uint32_t guest_uid;
    uint32_t host_cpu;
};

enum ob_route_result {
    OB_ROUTE_OK,
    OB_ROUTE_BAD_ACCESS,
    OB_ROUTE_UNSUPPORTED,
    OB_ROUTE_UNKNOWN,
    OB_ROUTE_OFFLINE,
};

/* Decode a full guest GICD_IROUTER write. Never dispatch a physical IRQ. */
enum ob_route_result ob_irouter_plan(uint64_t offset, unsigned bytes, uint64_t value,
                                     uint32_t online, struct ob_spi_target *out);
#endif
