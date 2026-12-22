#include "topology.h"

static const uint8_t host_cpu_ids[OB_VCPUS] = {0,1,2,3,4,5,6,7,10,11,12,13};

int ob_host_cpu(unsigned vcpu)
{
    return vcpu < OB_VCPUS ? host_cpu_ids[vcpu] : -1;
}

int ob_vcpu(unsigned host_cpu)
{
    for (unsigned i = 0; i < OB_VCPUS; ++i)
        if (host_cpu_ids[i] == host_cpu) return (int)i;
    return -1;
}

/* Model for offline guest tables only. No physical register is read here. */
int ob_guest_affinity(unsigned vcpu, uint64_t *mpidr)
{
    if (!mpidr || vcpu >= OB_VCPUS) return -1;
    unsigned cluster = vcpu / 4;
    *mpidr = ((uint64_t)(cluster != 0) << 16) | (cluster << 8) | (vcpu % 4);
    return 0;
}

/* Match the four affinity fields used by smp_get_id. Its miss value is CPU 0. */
int ob_checked_vcpu(unsigned host_cpu, uint64_t observed, uint64_t requested)
{
    const uint64_t affinity = UINT64_C(0xff00ffffff);
    if ((observed ^ requested) & affinity) return -1;
    return ob_vcpu(host_cpu);
}
