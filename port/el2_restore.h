/* Sous bhl, un seul vCPU. Les deux entrées initiales ont été contrôlées
 * avant le premier retrait. Ne jamais écraser une traduction inconnue. */
OB_LAB_TEXT static bool ob_lab_restore(void)
{
    if (!ob_lab_slot_is(ADT, 0)) {
        if (!ob_lab_slot_is(ADT, BACKING | 0x7ff) || !hv_window_map_page(ADT, 0))
            return false;
        hv_window_sync(true);
        if (!ob_lab_slot_is(ADT, 0))
            return false;
    }
    if (ob_lab_slot_is(BOOT_ARGS, NEW_ARGS | 0x7ff)) {
        if (!hv_window_map_page(BOOT_ARGS, 0))
            return false;
        hv_window_sync(true);
        if (!ob_lab_slot_is(BOOT_ARGS, 0))
            return false;
    }
    if (ob_lab_slot_is(BOOT_ARGS, 0)) {
        if (!hv_window_map_page(BOOT_ARGS, BOOT_ARGS))
            return false;
        hv_window_sync(false);
    }
    return ob_lab_slot_is(BOOT_ARGS, BOOT_ARGS | 0x7ff) && ob_lab_slot_is(ADT, 0);
}

OB_LAB_TEXT static bool ob_lab_apply(bool allow_retry)
{
    for (;;) {
        if (replace_args()) {
            if (hv_window_map_page(ADT, BACKING)) {
                hv_window_sync(false);
                if (ob_lab_slot_is(ADT, BACKING | 0x7ff))
                    return true;
                retry_status = VERIFY_FAILED;
            } else {
                retry_status = MAP_FAILED;
            }
        }
        if (retry_status == BAD_SOURCE)
            return false;
        if (!ob_lab_restore())
            return refuse(RESTORE_FAILED);
        /* Uniquement en mode 2, une seule nouvelle tentative après un
         * refus de l'API de pagination, sans quitter EL2 entre les deux. */
        if (!allow_retry || retry_status != MAP_FAILED)
            return false;
        allow_retry = false;
        retry_status = BUSY;
    }
}
