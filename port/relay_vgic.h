#ifndef OB_RELAY_VGIC_H
#define OB_RELAY_VGIC_H
bool ob_spi_online(int cpu);
bool ob_spi_bind(u32 hw, u32 spi, u64 affinity, u8 priority);
bool ob_spi_bound(u32 spi);
bool ob_spi_can_enable(u32 spi);
bool ob_spi_source(u32 reason);
void ob_spi_drain(void);
void ob_spi_end(u32 spi, bool enabled);
#endif
