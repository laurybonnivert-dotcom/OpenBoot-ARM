# Récupération des blocages SMP dans m1n1 · 22 décembre 2026

Le profil de laboratoire `t6040-smp` applique le [correctif](../port/smp_recovery.patch) après les adaptations de `t6040-stop`. Le [témoin](mu-smc.md) garde ses attentes initiales. Le changement concerne le lancement PSCI du J614s. Les deux constructions propres donnent les mêmes [empreintes](t6040-smp.sha256).

Le [profil suivant](mu-pending.md) ajoute la surveillance de ON_PENDING et teste les entrées en parallèle avec les deux images complètes.

## Où le primaire reprend la main

Le [nouvel envoi](../port/smp_send.h) utilise la boîte SMP de m1n1. Il refuse de remplacer une commande occupée, publie ses arguments avant la cible et distingue l’accusé de réception de la fin de la commande. Chaque attente a un budget de 8 192 tours. Cette valeur sert au banc et reste à calibrer sur une horloge. Les deux premières attentes étaient cachées dans la préparation de la MMU.

| Phase conservée en cas d’échec | Commande | Événement attendu | CPU de la sonde |
|---|---|---|---|
| 4 | mmu_secondary_setup | Réception | 1 |
| 5 | mmu_secondary_setup | Fin | 2 |
| 6 | hv_init_secondary | Réception | 3 |
| 7 | hv_init_secondary | Fin | 4 |
| 8 | hv_enter_secondary | Réception | 5 |

Le [lancement](../port/smp_start.h) réserve un emplacement par cœur. À la dernière commande, l’admission du secondaire et l’annulation par le demandeur utilisent la [même opération atomique](../port/smp_gate.h). Seul le secondaire admis se déclare démarré et rejoint le masque invité. Si l’annulation gagne, CPU_ON renvoie INTERNAL_FAILURE (−6), AFFINITY_INFO indique OFF et une nouvelle tentative renvoie DENIED (−3). La boîte, le contexte et la pile restent réservés pour la session. Une entrée tardive annulée rejoint la boucle WFE locale. Le primaire et les autres cœurs continuent.

Après un accusé de réception réussi, un cœur peut encore rester ON_PENDING. La sonde conserve chaque page réservée et rend la main au shell après quatre consultations. Un secondaire accepté peut donc écrire après la sortie de la sonde. Il reste à borner ce cas dans m1n1, vérifier les droits et les attributs de la page d’entrée au-delà du contrôle de largeur (44 bits), puis valider la cohérence des caches et le routage des interruptions.

## Ce que les essais établissent

- [Mu et la sonde EFI](../tests/test_mu_smc.py) enchaînent les cinq pannes avant de lancer le CPU 11. Les deux démarrages reviennent au shell. Le premier observe une écriture en EL1h après deux réponses ON_PENDING. Le second contrôle l’écriture après EFI_TIMEOUT. Le [modèle de transport](../tests/smp_recovery.py) simule notamment les réponses de la MMU et les IPI.
- [Unicorn](../tests/test_mu_fence.py) exécute le gestionnaire compilé avec cinq piles EL2. Les demandes des CPU 7 à 11 sont toutes suspendues avant la première réponse. Chaque doublon renvoie −5. La reprise en ordre inverse donne un échec du CPU 10 et quatre demandes encore en attente d’entrée. L’essai distinct d’arrivée annulée atteint WFE et le primaire répond encore à PSCI_VERSION. Une seule instance alterne les contextes.
- [QEMU virt](../tests/qemu_parallel.c) lance douze vCPU avec TCG multithread. Le CPU 0 coordonne, les CPU 1 à 5 demandent les lancements des CPU 7 à 11 et le CPU 6 reste en réserve. Une barrière empêche toute admission avant les cinq publications finales. Les cinq admissions réussissent dans le scénario normal. En retardant le CPU 11 jusqu’à l’annulation, seuls les quatre autres rejoignent le masque. Les adresses, les contextes et les états finaux sont vérifiés. Dix répétitions des deux scénarios ont réussi.
- Le [banc QEMU](../scripts/qemu-parallel.py) compile les mêmes fonctions d’envoi, d’arbitrage et de lancement en EL1 avec un budget de 2 000 000 tours pour tenir compte de l’ordonnancement de l’hôte. Il simule la plateforme, la MMU et les opérations EL2. L’exécution simultanée de Mu avec m1n1 complet et le matériel M4 Pro restent à valider.

## Sources comparées

La fabrication reste sur 57541fa9. Les boucles de [smp.c](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/smp.c) sont identiques dans [le développement 9cd80ac6](https://github.com/paulsmir/m1n1_windows/blob/9cd80ac652ac404e92ae279deeaec8c629d7d184/src/smp.c). Les différences dans hv.c et hv_psci.c restent séparées du profil. La lecture de [memory.c](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/memory.c#L577-L581) complète les [tests amont de publication SMP](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/python/test_proxyclient/test_m1n1/test_smp_secondary_launch.py) qui vérifient l’ordre et les barrières dans les sources.

Les notices de smp.c, memory.c et hv.c indiquent MIT, celle de hv_psci.c MIT ou BSD-3-Clause et celle de hv_vgic.c BSD-2-Clause-Patent ou MIT. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d restent inchangés. Le banc réutilise [Mu et Unicorn](mu-smc.md), [QEMU 11.2.0](qemu.md) et les [outils déjà audités](../LICENSES.md). Les [douze références de veille](upstream-refs.txt) sont stables. [Procédure et résultats](../TESTS.md#smp-recovery).
