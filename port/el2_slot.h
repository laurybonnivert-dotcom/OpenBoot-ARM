/* Dans hv_vm.c, profil de simulation à 44 bits. Un échec de
 * hv_stage2_get_leaf ne prouve pas qu'une entrée L3 vaut zéro. */
__attribute__((noinline, section(".ob_lab")))
bool ob_lab_slot_is(u64 ipa, u64 expected)
{
    if (!hv_Ltop || vaddr_bits != 44 || ipa >= BIT(44))
        return false;
    const u64 *table = hv_Ltop;
    for (unsigned shift = VADDR_L1_OFFSET_BITS; shift > VADDR_L3_OFFSET_BITS; shift -= 11) {
        u64 entry = table[(ipa >> shift) & MASK(11)];
        u64 base = entry & PTE_TARGET_MASK;
        if (!base || entry != (base | PTE_VALID | PTE_TYPE))
            return false;
        table = (const u64 *)base;
    }
    return table[(ipa >> VADDR_L3_OFFSET_BITS) & MASK(11)] == expected;
}
