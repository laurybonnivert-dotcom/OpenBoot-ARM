#include "pcie_layout.h"

static int equal(const char *a, const char *b)
{
    if (!a) return 0;
    while (*b && *a == *b) { ++a; ++b; }
    return *a == *b;
}

/* Model only the 4-port layout measured on the lab Mac. An absent bridge
 * is not a usable port, even when its register descriptors are present. */
int ob_pcie_plan_j614s(const char *node, const char *compat, unsigned ports,
                       const uint64_t *sizes, unsigned count, unsigned bridges,
                       unsigned port, struct ob_pcie_plan *out)
{
    enum { shared = 7, stride = 7 };
    if (!out || !sizes || !equal(node,"apcie0") || !equal(compat,"apcie,t6040"))
        return -1;
    if (ports != 4 || count != shared + ports * stride || port >= ports ||
        bridges >> ports || !(bridges & (1u << port)))
        return -1;
    /* Bounds for the two modelled PHY offsets and descriptor granularity.
     * This is not a check of every register used by a future driver. */
    if (sizes[2] < 0x8008) return -1;
    for (unsigned i = 0; i < count; ++i)
        if (!sizes[i] || (sizes[i] % 0x4000)) return -1;
    unsigned first = shared + port * stride;
    *out = (struct ob_pcie_plan){
        .phy_reg=2, .common_offset=0x4000, .phy_offset=0x8000, .reset_mask=1u<<4,
        .port_reg=first, .ltssm_reg=first+1, .port_phy_reg=first+2, .intr2axi_reg=first+4
    };
    return 0;
}
