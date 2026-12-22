#ifndef OB_AFFINITY_H
#define OB_AFFINITY_H
#include "topology.h"
#include <stddef.h>

/* Values are normalized MADT affinity fields, never raw MPIDR_EL1 flags. */
enum ob_domain { OB_VM, OB_LAB };
struct ob_affinity_map {
    uint64_t vm[OB_VCPUS];
    uint64_t lab[OB_VCPUS];
    uint32_t ready;
};

int ob_affinity_init(struct ob_affinity_map *map, const uint8_t *vm, size_t vm_size,
                     const uint8_t *lab, size_t lab_size);
/* Return guest UID or -1. On success write the other domain's affinity. */
int ob_translate(const struct ob_affinity_map *map, enum ob_domain source,
                 uint64_t affinity, uint32_t online, uint64_t *result);
#endif
