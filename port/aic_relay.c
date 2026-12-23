#include "aic_relay.h"
#include "irouter.h"
#include "topology.h"

/* Identifiants AIC et GIC sur dix bits, UID sur quatre bits.
 * Une source de niveau reste masquée jusqu'à l'EOI de la bonne cible. */
#define ACTIVE (1u << 24)

static int valid(unsigned hw, unsigned spi)
{
    return hw >= 32 && hw <= 1019 && spi >= 32 && spi <= 1019 && spi != 64;
}

static uint32_t pack(unsigned hw, unsigned spi, unsigned uid)
{
    return hw | (spi << 10) | (uid << 20);
}

/* Retourner le cpu-id hôte à réveiller, ou -1 sans modifier la demande. */
int ob_relay_offer(struct ob_relay *box, unsigned hw, unsigned spi, uint64_t affinity,
                   uint32_t eligible)
{
    struct ob_spi_target target;
    if (!box || !valid(hw, spi) ||
        ob_irouter_plan(0x6000 + 8 * spi, 8, affinity, eligible, &target) != OB_ROUTE_OK)
        return -1;
    uint32_t empty = 0;
    uint32_t token = pack(hw, spi, target.guest_uid);
    if (!__atomic_compare_exchange_n(&box->token, &empty, token, 0,
                                     __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE))
        return -1;
    return (int)target.host_cpu;
}

/* Un refus conserve la demande. Zéro ne désigne jamais un SPI. */
unsigned ob_relay_take(struct ob_relay *box, unsigned host, uint32_t eligible, unsigned lr,
                       unsigned count)
{
    if (!box || count > 16 || lr >= count || eligible >> OB_VCPUS)
        return 0;
    int uid = ob_vcpu(host);
    if (uid < 0 || !(eligible & (1u << uid)))
        return 0;
    uint32_t token = __atomic_load_n(&box->token, __ATOMIC_ACQUIRE);
    unsigned spi = (token >> 10) & 1023;
    if ((token >> 20) != (unsigned)uid || !valid(token & 1023, spi))
        return 0;
    if (!__atomic_compare_exchange_n(&box->token, &token, token | ACTIVE, 0,
                                     __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE))
        return 0;
    return spi;
}

int ob_relay_eoi(struct ob_relay *box, unsigned host, unsigned spi, unsigned hw)
{
    int uid = ob_vcpu(host);
    if (!box || uid < 0 || !valid(hw, spi))
        return 0;
    uint32_t token = ACTIVE | pack(hw, spi, (unsigned)uid);
    return __atomic_compare_exchange_n(&box->token, &token, 0, 0,
                                       __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE);
}
