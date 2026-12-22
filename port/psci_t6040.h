/* Profil J614s du banc, intégré uniquement dans hv_psci.c de t6040-stop. */
#include "topology.h"

static bool ob_cpu_property(int node, const char *name, u32 *out)
{
    u32 len;
    const void *value = adt_getprop(adt, node, name, &len);
    if (!value || len != sizeof(*out))
        return false;
    memcpy(out, value, sizeof(*out));
    return true;
}

static void ob_psci_online(unsigned cpu)
{
    unsigned parent = psci_cpu_nodes[cpu].parent_node;
    for (unsigned level = 1; level <= PSCI_MAX_POWER_LEVEL; ++level) {
        hv_psci_set_non_cpu_power_domain_node_local_state(parent, PSCI_ON_STATE);
        hv_psci_set_requested_local_power_state(level, cpu, PSCI_ON_STATE);
        parent = psci_non_cpu_nodes[parent].parent_node;
    }
    psci_cpu_data_array[cpu].local_cpu_state = PSCI_ON_STATE;
    __atomic_store_n(&psci_cpu_data_array[cpu].affinity_state, AFFINITY_STATE_ON, __ATOMIC_RELEASE);
}

/* Seul le secondaire confirme sa présence à la frontière de hv_enter_guest. */
bool ob_psci_ready(void)
{
    int cpu = ob_vcpu(smp_id());
    if (cpu < 0 || __atomic_load_n(&psci_cpu_data_array[cpu].affinity_state,
                                   __ATOMIC_ACQUIRE) != AFFINITY_STATE_ON_PENDING)
        return false;
    ob_psci_online(cpu);
    return true;
}

static bool ob_psci_init(void)
{
    static const unsigned char tree[] = {1, 3, 4, 4, 4};
    int nodes[OB_VCPUS] = {0};
    u64 affinity[OB_VCPUS];
    int boot = ob_vcpu(boot_cpu_idx);
    if (boot < 0 || !adt || psci_num_cores || boot_cpu_idx != smp_id())
        return false;
    int node = adt_path_offset(adt, "/cpus");
    if (node < 0 || adt_get_child_count(adt, node) != OB_VCPUS)
        return false;

    /* Ne jamais indexer les domaines compacts avec un cpu-id hôte. */
    ADT_FOREACH_CHILD(adt, node) {
        u32 slot, logical, reg;
        if (node <= 0 || !ob_cpu_property(node, "cpu-id", &slot) ||
            !ob_cpu_property(node, "logical-cpu-id", &logical) ||
            !ob_cpu_property(node, "reg", &reg) || logical >= OB_VCPUS ||
            slot >= MAX_CPUS || ob_vcpu(slot) != (int)logical || nodes[logical] ||
            ob_guest_affinity(logical, &affinity[logical]) != 0 ||
            reg != (affinity[logical] & 0xffff) ||
            ob_checked_vcpu(slot, smp_get_mpidr(slot), affinity[logical]) != (int)logical)
            return false;
        nodes[logical] = node;
    }

    psci_locks = malloc((tree[1] + 1) * sizeof(*psci_locks));
    if (!psci_locks)
        return false;
    psci_num_clusters = tree[1];
    for (unsigned i = 0; i <= psci_num_clusters; ++i)
        spin_init(&psci_locks[i]);
    psci_num_cores = hv_psci_populate_power_domain_tree(tree);
    if (psci_num_cores != OB_VCPUS)
        return false;
    hv_psci_update_power_level_limits();
    hv_psci_init_requested_local_power_states();
    for (unsigned i = 0; i < OB_VCPUS; ++i) {
        adt_cpu_nodes[i] = nodes[i];
        psci_cpu_nodes[i].mpidr = BIT(31) | affinity[i];
        spin_init(&psci_cpu_nodes[i].lock_for_cpu);
        psci_per_cpu_data_t *cpu = &psci_cpu_data_array[i];
        cpu->cpu_index = i;
        cpu->cluster_index = i / 4;
        cpu->die_index = 0;
        cpu->reg_value = affinity[i] & 0xffff;
        cpu->local_core_number = i % 4;
    }
    ob_psci_online(boot);
    psci_capabilities = PSCI_GENERIC_CAPABILITY;
    psci_capabilities |= define_psci_cap(PSCI_CPU_ON_ARM64_FUNCTION_ID);
    return true;
}

/* Seul le bit RES1 peut différer. Une case vide ne désigne jamais le CPU 0. */
static int ob_psci_target(u64 target)
{
    for (unsigned i = 0; i < psci_num_cores; ++i)
        if (adt_cpu_nodes[i] && (target | BIT(31)) == psci_cpu_nodes[i].mpidr)
            return i;
    return -1;
}

static bool ob_psci_supported(u64 id)
{
    return id == PSCI_GET_VERSION_FUNCTION_ID || id == PSCI_FEATURES_FUNCTION_ID ||
           id == PSCI_CPU_ON_ARM32_FUNCTION_ID || id == PSCI_CPU_ON_ARM64_FUNCTION_ID ||
           id == PSCI_AFFINITY_INFO_ARM32_FUNCTION_ID || id == PSCI_AFFINITY_INFO_ARM64_FUNCTION_ID;
}

/* Les appels de gestion physique (arrêt, reset, veille) restent hors profil. */
static int ob_psci_request(const u64 *regs)
{
    u64 id = regs[0];
    if (!ob_psci_supported(id))
        return PSCI_STATUS_NOT_SUPPORTED;
    if (id == PSCI_GET_VERSION_FUNCTION_ID)
        return PSCI_VERSION;
    if (id == PSCI_FEATURES_FUNCTION_ID)
        return ob_psci_supported((u32)regs[1]) ? PSCI_STATUS_SUCCESS : PSCI_STATUS_NOT_SUPPORTED;

    u64 mask = (id & SMC_64_FUNCTION) ? ~0ULL : 0xffffffffULL;
    int cpu = ob_psci_target(regs[1] & mask);
    if (cpu < 0)
        return PSCI_STATUS_INVALID_PARAMETERS;
    affinity_info_state_t *status = &psci_cpu_data_array[cpu].affinity_state;
    affinity_info_state_t state = __atomic_load_n(status, __ATOMIC_ACQUIRE);
    u64 arg = regs[2] & mask;
    if (id == PSCI_AFFINITY_INFO_ARM32_FUNCTION_ID || id == PSCI_AFFINITY_INFO_ARM64_FUNCTION_ID)
        return arg == 0 ? state : PSCI_STATUS_INVALID_PARAMETERS;
    if (state == AFFINITY_STATE_ON)
        return PSCI_STATUS_ALREADY_ON;
    if (state == AFFINITY_STATE_ON_PENDING)
        return PSCI_STATUS_ON_PENDING;
    if (!arg || (arg & 3))
        return PSCI_STATUS_INVALID_ADDRESS;
    int slot = ob_host_cpu(cpu);
    if (slot < 0 || !smp_is_alive(slot))
        return PSCI_STATUS_OPERATION_DENIED;
    u64 args[4] = {regs[3] & mask, 0, 0, 0};
    if (!__atomic_compare_exchange_n(status, &state, AFFINITY_STATE_ON_PENDING,
                                     false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE))
        return state == AFFINITY_STATE_ON ? PSCI_STATUS_ALREADY_ON : PSCI_STATUS_ON_PENDING;
    hv_start_secondary(slot, (void *)arg, args);
    return PSCI_STATUS_SUCCESS;
}
