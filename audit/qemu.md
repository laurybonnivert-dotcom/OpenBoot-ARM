# Premier démarrage UEFI ARM64 générique en VM · 22 décembre 2026

Le firmware EDK2 fourni par QEMU a démarré sur la machine virtuelle virt et a lancé l’application ARM64 du projet depuis un volume FAT16 virtuel en lecture seule. La console identifie le firmware edk2-stable202608-prebuilt.qemu.org. Cette étape valide le chemin de chargement EFI et la publication ACPI dans ce firmware générique. Le firmware Apple Mu, m1n1 et Windows restent hors de ce démarrage.

## Essais réalisés

| VM | Résultat observé |
|---|---|
| 12 vCPU, trois clusters de quatre, GICv3 | Douze entrées GICC actives lues dans la MADT de QEMU. Trois tables de test publiées, relues et retirées. |
| 2 vCPU, interruption volontaire | Arrêt de la publication après la deuxième table. Retrait des deux tables en ordre inverse et vérification de l’état initial. |
| 2 vCPU, marque absente | Refus avant tout appel d’installation. Une nouvelle tentative du gestionnaire de démarrage est admise uniquement si elle se termine aussi par un refus. |

L’application exige la marque OBTEST dans le champ OEM de la FADT. Elle enregistre les adresses et CRC32 des tables initiales de la XSDT, puis utilise EFI_ACPI_TABLE_PROTOCOL. Après chaque opération, elle retrouve le RSDP et la XSDT, vérifie les sommes de contrôle, le nombre de tables, les références et CRC initiaux, puis compare les copies installées octet par octet. La restauration concerne les entrées de la XSDT et les tables référencées. Le firmware peut déplacer le RSDP ou la XSDT.

Le banc vérifie d’abord les empreintes des trois fichiers AML compilés. Pour éviter des définitions matérielles concurrentes, il remplace leurs signatures par OEM0, OEM1 et OEM2 et recalcule les sommes de contrôle. Les données de la MADT, de la PPTT et de la GTDT sont ainsi transportées sans remplacer les descriptions actives de la VM. Ce test ne prouve pas qu’un système d’exploitation puisse les utiliser pour démarrer.

## Écart de topologie

| UID | MPIDR dans la MADT de QEMU | MPIDR du modèle J614sAP |
|---|---|---|
| 0 à 3 | 0 à 3 | 0 à 3 |
| 4 à 7 | 4 à 7 | 0x10100 à 0x10103 |
| 8 à 11 | 8 à 11 | 0x10200 à 0x10203 |

La comparaison exécutée dans la VM confirme les huit écarts. La fonction virt_cpu_mp_affinity de QEMU 11.2.0 regroupe jusqu’à 16 cœurs par champ Aff0 avec GICv3. Le paramètre de trois clusters ne suffit donc pas à reproduire le modèle M4 Pro. Ces données ne mesurent pas les MPIDR physiques et ne prouvent pas que les douze cœurs ont exécuté du code invité.

## Limites et isolation

Le journal EDK2 signale des échecs de démarrage de certaines images, une initialisation ArmTrngLib incomplète et un TPM absent. La sonde démarre malgré ces messages. Leurs conséquences pour Windows restent à étudier. Aucun TPM ni démarrage sécurisé n’a été validé.

QEMU utilise TCG, 512 Mio de mémoire, aucun réseau et aucun partage de dossier. Le code EDK2 et le disque FAT sont en lecture seule. Chaque scénario repart d’une copie temporaire des variables UEFI sur le SSD externe. Le programme hôte arrête sa propre VM après le marqueur final ou après 90 secondes. Aucune opération ne cible le firmware, les partitions ou les paramètres de démarrage du Mac. L’instance Lima existante est restée intacte.

## Conversion des affinités par UID

Le module port/affinity.c indexe les deux MADT par UID ACPI, indépendamment de la position de leurs entrées GICC. Les deux domaines restent explicites. Le profil de laboratoire impose les affinités J614sAP synthétiques. Le domaine VM accepte des affinités uniques sur les quatre champs, puis le scénario QEMU vérifie le profil attendu propre à virt.

Dans la VM à douze cœurs, le programme traduit chaque affinité de QEMU vers le modèle puis en sens inverse. Il calcule ensuite la cible de l’INTID 32 et contrôle la conversion du cpu-id obtenu en UID invité. Après installation, il utilise la copie OEM0 relue dans la XSDT. Le contrôle est répété après chaque modification de la liste de tables. Le marqueur TRANSLATED est émis après les douze allers-retours initiaux. Aucune interruption physique ou virtuelle n’est envoyée par ce test.

Une initialisation échouée invalide la correspondance précédente. Les entrées absentes, désactivées, dupliquées, mal dimensionnées ou incompatibles sont refusées. La valeur de sortie en cas d’échec est UINT64_MAX afin de distinguer l’erreur du cœur zéro.
