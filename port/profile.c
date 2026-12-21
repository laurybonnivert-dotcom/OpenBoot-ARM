#include <stdint.h>
struct ob_host {
    uint32_t chip, board, performance, efficiency, clusters, count;
    uint64_t ram;
    uint32_t unit[12]; /* IODeviceTree addresses, not guest MPIDRs */
};
/* Exact lab fixture only. Never grants permission to boot. */
int ob_matches_lab_host(const struct ob_host *h) {
    if (!h || h->chip != 0x6040 || h->board != 4 ||
        h->performance != 8 || h->efficiency != 4 || h->clusters != 3 ||
        h->count != 12 || h->ram != (24ULL << 30))
        return 0;
    unsigned seen = 0;
    for (unsigned i = 0; i < h->count; ++i) {
        unsigned cluster = h->unit[i] >> 8, core = h->unit[i] & 255;
        if (cluster >= 3 || core >= 4) return 0;
        seen |= 1u << (4 * cluster + core);
    }
    return seen == 0xfff;
}
