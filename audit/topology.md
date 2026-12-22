# J614sAP · topologie expérimentale

| Cluster | Type macOS | cpu-id observé | UID invité proposé | MPIDR invité simulé |
|---|---|---|---|---|
| 0 | E | 0 à 3 | 0 à 3 | 0x00000 à 0x00003 |
| 1 | P | 4 à 7 | 4 à 7 | 0x10100 à 0x10103 |
| 2 | P | 10 à 13 | 8 à 11 | 0x10200 à 0x10203 |

Le relevé filtré vient de IODeviceTree sur Mac16,8. Les valeurs reg et cpu-id ne donnent pas directement MPIDR_EL1. Le modèle suit les conventions d’affinité du profil J313 sur un troisième cluster. Aucune hypothèse de routage réel ne doit être déduite des essais.

Dans la révision 57541fa9, smp.c indexe sa table par cpu-id. hv_vgic.c utilise smp_get_mpidr(cpu_num) pour construire GICR_TYPER et smp_get_id pour le sens inverse. Une boucle directe de 0 à 11 avec ce relevé manquerait les CPU 12 et 13 et viserait deux emplacements absents. Le cas T6040 est commenté dans hv_vgicv3_init. Aucun profil de démarrage T6040 n’est actif dans cette fonction. Vérifier également PSCI, les IPI et les références à smp_get_mpidr dans hv_exc.c avant intégration.

Les bases invitées proposées sont celles du profil 42 bits de m1n1. GICD à 0x5000000000, GICR à 0x5100000000 sur 0x180000 octets, ITS à 0x5200000000. Les IRQ PMU sont laissées à zéro. Les temporisateurs et l’interruption de maintenance sont hérités de la référence M1. Ces valeurs ne sont pas validées sur le M4 Pro. Les tables modifiées restent dans build et ne remplacent ni le FD J313 ni les sources Mu.

## Émulation AArch64 sur données contrôlées

Le banc charge quatre fonctions du m1n1.bin du prototype, aux offsets vérifiés dans deux éditions de liens. Il fournit une table de 24 emplacements en mémoire virtuelle. Seules les douze positions indiquées par le relevé CPU sont remplies avec les affinités de la MADT expérimentale. Le code C de port est lié séparément. Chaque appel est limité à 2 048 instructions et doit rejoindre son adresse de retour.

| vCPU | Lecture directe de la table simulée | Emplacement après conversion | Affinité attendue |
|---|---|---|---|
| 0 à 7 | conforme | 0 à 7 | conforme à la MADT |
| 8 | 0, emplacement vide | 10 | 0x10200 |
| 9 | 0, emplacement vide | 11 | 0x10201 |
| 10 | 0x10200 | 12 | 0x10202 |
| 11 | 0x10201 | 13 | 0x10203 |

Dans ce scénario, smp_get_id renvoie 0 pour une affinité inconnue et pour le premier cœur. La fonction de laboratoire ob_checked_vcpu écarte les numéros hors profil et compare les quatre champs d’affinité avec la valeur relue sur le candidat. Cette vérification suppose une table initialisée, avec des affinités uniques dans le même espace de numérotation. Avant de lier le modèle à l’hyperviseur, il faudra distinguer les affinités physiques de celles exposées à l’invité et vérifier les CPU réellement en ligne.

Les autres appels vérifient le rôle initial, le décodage des douze plages GICR et le calcul des indices PCIe. Aucun contrôleur n’est émulé. Aucune instruction de démarrage, d’initialisation EL2 ou d’accès au matériel n’est lancée.

## Interruptions logicielles entre vCPU

Dans hv_exc.c de 57541fa9, le traitement de ICC_SGI1R_EL1 compare smp_id() à l’indice de boucle pour exclure l’émetteur. Pour les listes ciblées, il lit smp_get_mpidr(cpu). Ces deux usages nécessitent de définir précisément le domaine de chaque identifiant avant de passer à douze vCPU.

Le modèle isolé port/sgi.c convertit le cpu-id émetteur en UID invité, applique le masque des vCPU en ligne et produit deux masques distincts. Par exemple, avec seulement les vCPU 8 et 11 en ligne, une diffusion depuis le cpu-id 10 doit atteindre le vCPU 11, donc le cpu-id 13. Une liste ciblant les quatre cœurs du dernier cluster avec les mêmes CPU actifs doit sélectionner les deux.

Les champs testés sont ceux de hv_vgic.h, lignes 200 à 211. Le laboratoire refuse les listes vides et les sélections de plage RS autres que zéro en mode liste. Une affinité sans correspondance produit des masques vides. Les tests émulent le nouveau calcul C uniquement. L’injection, les priorités, les files d’attente, la concurrence et les registres AIC ne sont pas couverts.

## Comparaison indépendante avec Asahi Linux · 22 décembre 2026

Dans [t6040-j614s.dts](https://github.com/AsahiLinux/linux/blob/8488d50bbc52ada419f972adb8625a20d0d096a5/arch/arm64/boot/dts/apple/t6040-j614s.dts), le J614s inclut t6040.dtsi qui hérite de [t6041.dtsi](https://github.com/AsahiLinux/linux/blob/8488d50bbc52ada419f972adb8625a20d0d096a5/arch/arm64/boot/dts/apple/t6041.dtsi). La description commune donne seize valeurs CPU reg. Le test associe chaque relevé macOS au type E ou P et aux seize bits faibles de reg. Les douze correspondances sont uniques et concordent intégralement avec les affinités de la MADT de laboratoire. Quatre valeurs ne sont pas représentées sur cette machine, 0x10104, 0x10105, 0x10204 et 0x10205. Cette concordance constitue un contrôle documentaire. Une lecture de MPIDR_EL1 sur chaque cœur actif reste nécessaire pour la validation matérielle.
