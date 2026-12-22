#ifndef OB_PCIE_LAYOUT_H
#define OB_PCIE_LAYOUT_H
#include <stdint.h>
/* IODeviceTree indices and offsets only. No physical addresses or I/O. */
struct ob_pcie_plan {
    uint32_t phy_reg, common_offset, phy_offset, reset_mask;
    uint32_t port_reg, ltssm_reg, port_phy_reg, intr2axi_reg;
};
int ob_pcie_plan_j614s(const char *node, const char *compat, unsigned ports,
                       const uint64_t *sizes, unsigned count, unsigned bridges,
                       unsigned port, struct ob_pcie_plan *out);
#endif
