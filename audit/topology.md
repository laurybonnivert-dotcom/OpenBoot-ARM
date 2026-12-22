# J614sAP · topologie expérimentale

| Cluster | Type macOS | cpu-id observé | UID invité proposé | MPIDR invité simulé |
|---|---|---|---|---|
| 0 | E | 0 à 3 | 0 à 3 | 0x00000 à 0x00003 |
| 1 | P | 4 à 7 | 4 à 7 | 0x10100 à 0x10103 |
| 2 | P | 10 à 13 | 8 à 11 | 0x10200 à 0x10203 |

Le relevé filtré vient de IODeviceTree sur Mac16,8. Les valeurs reg et cpu-id ne donnent pas directement MPIDR_EL1. Le modèle suit les conventions d’affinité du profil J313 sur un troisième cluster. Aucune hypothèse de routage réel ne doit être déduite des essais.

Dans la révision 57541fa9, smp.c indexe sa table par cpu-id. hv_vgic.c utilise smp_get_mpidr(cpu_num) pour construire GICR_TYPER et smp_get_id pour le sens inverse. Une boucle directe de 0 à 11 avec ce relevé manquerait les CPU 12 et 13 et viserait deux emplacements absents. Le cas T6040 est commenté dans hv_vgicv3_init. Aucun profil de démarrage T6040 n’est actif dans cette fonction. Vérifier également PSCI, les IPI et les références à smp_get_mpidr dans hv_exc.c avant intégration.

Les bases invitées proposées sont celles du profil 42 bits de m1n1. GICD à 0x5000000000, GICR à 0x5100000000 sur 0x180000 octets, ITS à 0x5200000000. Les IRQ PMU sont laissées à zéro. Les temporisateurs et l’interruption de maintenance sont hérités de la référence M1. Ces valeurs ne sont pas validées sur le M4 Pro. Les tables modifiées restent dans build et ne remplacent ni le FD J313 ni les sources Mu.
