#include "affinity.h"

#define ALL_CPUS ((1U << OB_VCPUS) - 1)
#define AFFINITY_FIELDS UINT64_C(0xff00ffffff)

static uint64_t read_le(const uint8_t *p, unsigned bytes)
{
    uint64_t value = 0;
    for (unsigned i = 0; i < bytes; ++i) value |= (uint64_t)p[i] << (8 * i);
    return value;
}

/* Index GICC records by Processor UID. The copies published by our VM use OEM0. */
static int parse(const uint8_t *data, size_t length, enum ob_domain domain, uint64_t *ids)
{
    if (!data || length < 44 || length > 1024*1024 || read_le(data + 4, 4) != length)
        return -1;
    uint64_t signature = read_le(data, 4);
    if (signature != 0x43495041 && !(domain == OB_LAB && signature == 0x304d454f))
        return -1;
    uint8_t sum = 0;
    for (size_t i = 0; i < length; ++i) sum += data[i];
    if (sum) return -1;

    uint32_t seen = 0;
    for (size_t pos = 44; pos < length; ) {
        const uint8_t *entry = data + pos;
        size_t left = length - pos;
        if (left < 2 || entry[1] < 2 || entry[1] > left) return -1;
        if (entry[0] == 11) {
            if (entry[1] != 80 || !(entry[12] & 1)) return -1;
            uint32_t uid = (uint32_t)read_le(entry + 8, 4);
            uint64_t affinity = read_le(entry + 68, 8);
            if (uid >= OB_VCPUS || (seen & (1U << uid)) || (affinity & ~AFFINITY_FIELDS))
                return -1;
            for (unsigned i = 0; i < OB_VCPUS; ++i)
                if ((seen & (1U << i)) && ids[i] == affinity) return -1;
            if (domain == OB_LAB) {
                uint64_t expected;
                if (ob_guest_affinity(uid, &expected) || affinity != expected) return -1;
            }
            ids[uid] = affinity;
            seen |= 1U << uid;
        }
        pos += entry[1];
    }
    return seen == ALL_CPUS ? 0 : -1;
}

int ob_affinity_init(struct ob_affinity_map *map, const uint8_t *vm, size_t vm_size,
                     const uint8_t *lab, size_t lab_size)
{
    if (!map) return -1;
    map->ready = 0;
    if (parse(vm, vm_size, OB_VM, map->vm) || parse(lab, lab_size, OB_LAB, map->lab))
        return -1;
    map->ready = ALL_CPUS;
    return 0;
}

int ob_translate(const struct ob_affinity_map *map, enum ob_domain source,
                 uint64_t affinity, uint32_t online, uint64_t *result)
{
    if (!result) return -1;
    *result = UINT64_MAX;
    if (!map || map->ready != ALL_CPUS || (source != OB_VM && source != OB_LAB) ||
        (online & ~ALL_CPUS)) return -1;
    const uint64_t *from = source == OB_VM ? map->vm : map->lab;
    const uint64_t *to = source == OB_VM ? map->lab : map->vm;
    for (unsigned i = 0; i < OB_VCPUS; ++i) {
        if (from[i] == affinity && (online & (1U << i))) {
            *result = to[i];
            return (int)i;
        }
    }
    return -1;
}
