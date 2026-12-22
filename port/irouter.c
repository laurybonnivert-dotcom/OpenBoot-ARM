#include "irouter.h"
#include "topology.h"

enum ob_route_result ob_irouter_plan(uint64_t offset, unsigned bytes, uint64_t value,
                                     uint32_t online, struct ob_spi_target *out)
{
    if (!out) return OB_ROUTE_BAD_ACCESS;
    *out = (struct ob_spi_target){0};
    /* J313 fork handles the standard SPI range. No partial register state here. */
    if (offset < 0x6100 || offset > 0x7fd8 || offset % 8 || bytes != 8 ||
        online >> OB_VCPUS)
        return OB_ROUTE_BAD_ACCESS;

    /* Only explicit Aff3:Aff2:Aff1:Aff0 targets, never IRM or reserved bits. */
    if (value & ~UINT64_C(0xff00ffffff)) return OB_ROUTE_UNSUPPORTED;
    for (unsigned uid = 0; uid < OB_VCPUS; ++uid) {
        uint64_t affinity;
        if (ob_guest_affinity(uid, &affinity) || affinity != value) continue;
        if (!(online & (1u << uid))) return OB_ROUTE_OFFLINE;
        int host = ob_host_cpu(uid);
        if (host < 0) return OB_ROUTE_UNKNOWN;
        *out = (struct ob_spi_target){
            .intid = (uint32_t)((offset - 0x6000) / 8),
            .guest_uid = uid,
            .host_cpu = (unsigned)host,
        };
        return OB_ROUTE_OK;
    }
    return OB_ROUTE_UNKNOWN;
}
