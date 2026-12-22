#ifndef OB_TOPOLOGY_H
#define OB_TOPOLOGY_H
#include <stdint.h>
/* J614sAP lab fixture, not a generic mapping for all M4 Pro SKUs. */
enum { OB_VCPUS = 12 };
int ob_host_cpu(unsigned vcpu);
int ob_vcpu(unsigned host_cpu);
int ob_checked_vcpu(unsigned host_cpu, uint64_t observed, uint64_t requested);
int ob_guest_affinity(unsigned vcpu, uint64_t *mpidr);
#endif
