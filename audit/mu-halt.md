# Après l’autorisation finale sur J614s

Le profil `t6040-halt` ajoute un retrait volontaire à [t6040-active](mu-active.md). Mu et m1n1 sont compilés et exécutés dans Unicorn. L’arrêt est celui d’un processeur invité. Le cœur hôte simulé attend en EL2, sans mise hors tension matérielle.

## De la demande à la confirmation

1. Après 8 192 tours au maximum, la [sonde Mu](../port/psci_probe.c) identifie un secondaire sans confirmation. Pour une seule cible ON_PENDING ou ON sans écriture, elle appelle le SMC privé `0xc200ff01` avec l’affinité dans X1 et X2 et X3 à zéro. Cette extension de laboratoire est distincte de PSCI CPU_OFF.
2. [m1n1](../port/smp_halt.h) vérifie que le demandeur est le primaire et que le destinataire est un secondaire connu du T6040. La transition atomique COMMITTED → STOP_REQUESTED réserve une seule demande. Une barrière précède l’IPI. Le primaire n’attend pas la réponse sous le verrou global.
3. [La cible](../port/smp_halt.patch) vérifie la demande avant le premier ERET, à l’entrée du vecteur EL2 après sauvegarde ou sur la voie du retour. Elle passe à PARKING, masque ses exceptions, efface sa présence et son bit dans le masque invité, puis publie HALTED et l’affinité OFF. Elle rejoint ensuite la boucle WFE. OFF atteste le retrait de l’invité. Le banc vérifie aussi que le cœur atteint WFE. Le contexte, la pile et la page restent réservés. Une nouvelle demande CPU_ON est refusée.
4. Mu lit au plus quatre fois AFFINITY_INFO. Même si la cible finit par se retirer, la sonde renvoie EFI_TIMEOUT pour le démarrage initial manqué. Le shell reprend dans les trois essais.

| Injection au CPU 11 | États après la commande | SMC au total | Masque final | Résultat |
|---|---|---:|---|---|
| Après la publication du bit invité, avant la publication ON | ON_PENDING puis OFF | 53 | `0x1cff` | Retrait avant le premier ERET |
| En EL1h avant la première écriture | ON puis OFF | 53 | `0x1cff` | Le vecteur FIQ reçoit la cible et la gare |
| Même point, sans livraison de l’interruption | ON quatre fois | 55 | `0x3cff` | OB_MU_UNCONFIRMED, emplacement 13 conservé |

Le [banc de démarrage](../tests/test_mu_halt.py) remplace l’envoi physique de l’IPI et, dans le second cas, construit le contexte de la FIQ. L’exécution reprend au vecteur compilé. La cible ne peut confirmer que si elle retrouve le contrôle. Le protocole ne garantit pas qu’une instruction invitée ne puisse plus s’exécuter entre la demande et le retrait.

## Si un rendez-vous devient obligatoire

Les [tests directs](../tests/test_mu_retire.py) alternent les contextes sur un moteur. Ils vérifient les arguments, les refus, les doublons, les demandes simultanément en attente sur trois cœurs et le retour hors ordre. Une heure de compteur simulé ne suffit pas à déclarer OFF une cible absente.

Deux essais retirent le bit du primaire pour modéliser son passage en EL2 et exécutent `hv_rendezvous`. Si la cible revient pendant l’IPI, le masque se vide et la fonction rend la main. Sans réponse, les 1 000 000 tours d’attente aboutissent au diagnostic `Failed to rendezvous`. Le test s’arrête avant l’impression et la panique. **Le retour au shell après la commande ne garantit donc pas que le prochain rendez-vous réussira.** Il faut encore déterminer quelles opérations peuvent être abandonnées sans changer les traductions partagées. Ignorer le bit d’une cible potentiellement active serait dangereux.

## Charge soutenue

Le CPU 0 appelle [la boucle AArch64](../port/mu_load.S) depuis la sonde chargée par le shell. Chacun des onze secondaires exécute une copie sans relogement dans sa page. Chaque lot comprend 4 096 additions avec écriture et relecture en RAM. Le [banc](../tests/test_mu_load.py) attend que les douze compteurs soient non nuls avant de démarrer la mesure sur l’horloge monotone de l’hôte. À chaque relevé, tous doivent avoir augmenté. Le banc signale ensuite la fin du calcul dans les douze pages. Le primaire retourne dans Mu et chaque secondaire rejoint son instruction WFE en EL1h.

Pour chaque page, le vérificateur indépendant exige `n = 4096 × lots` et `résultat = (adresse + n × (n + 1) / 2) modulo 2⁶⁴`. Les nombres de lots peuvent différer. Les SMC de lancement et de contrôle encadrent la charge. L’arrêt sur panne et la charge sont deux scénarios distincts.

## Mesure du 22 décembre 2026

Pendant **180,39 secondes** de mesure commune, chacun des douze compteurs a progressé sur les 168 intervalles. L’intervalle le plus long a duré 1,24 seconde. Les douze sommes finales concordent, pour 6 566 043 648 itérations au total, démarrage et fin des boucles inclus. Les 50 SMC et le retour au shell sont vérifiés. Ces relevés n’excluent pas des pauses plus courtes que l’intervalle de mesure.

| CPU invité | Lots terminés | CPU invité | Lots terminés |
|---|---:|---|---:|
| 0 | 52 888 | 6 | 139 222 |
| 1 | 138 310 | 7 | 137 666 |
| 2 | 139 057 | 8 | 138 898 |
| 3 | 139 010 | 9 | 146 037 |
| 4 | 138 250 | 10 | 147 614 |
| 5 | 139 050 | 11 | 147 036 |

## Portée et sources

- La construction conserve [hv.c](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c), [hv_asm.S](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_asm.S) et hv_exc.c sous MIT, ainsi que [hv_psci.c](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_psci.c) sous MIT ou BSD-3-Clause. Ces fichiers diffèrent sur la [branche de développement examinée](https://github.com/paulsmir/m1n1_windows/tree/9cd80ac652ac404e92ae279deeaec8c629d7d184/src). Les deux protections de quarantaine de la fabrication sont conservées. Gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d inchangés. Les [douze références suivies](upstream-refs.txt) sont stables au contrôle du 22 décembre.
- Les [tests SMP et SYSTEM_OFF amont](mu-active.md#références-comparées) couvrent le lancement et l’arrêt global. Comparaison avec [Linux arm64](https://github.com/torvalds/linux/blob/master/arch/arm64/kernel/smp.c) pour l’IPI et l’attente bornée, [TF-A](https://github.com/ARM-software/arm-trusted-firmware/blob/master/docs/design_documents/psci_osi_mode.rst) pour la distinction entre affinité et alimentation, [stress-ng](https://github.com/stress-ng/stress-ng/blob/master/QUICKSTART.md) pour la charge temporisée et [cpu-online](https://github.com/stress-ng/stress-ng/blob/master/stress-cpu-online.c) pour le changement d’état. Ces liens mobiles servent de comparaison. Aucun code de ces projets n’a été importé.
- Les [limites du banc](mu-pending.md) s’appliquent toujours, notamment l’indivisibilité de LDSETAL assurée par le banc, les registres Apple simulés et les horloges invitées pilotées. Les pages sont distinctes. Cet essai ne mesure ni les performances du M4 Pro, ni la cohérence des caches matériels, ni la tenue thermique. Les appels PSCI concurrents sous charge et le routage réel des IPI restent ouverts. Voir les [licences](../LICENSES.md) et la [reproduction](../TESTS.md#halt-mu).

## Contre-épreuve du 23 décembre

Après un premier intervalle de progression commune, le [banc](../tests/test_mu_stall.py) suspend uniquement le moteur du CPU 11. Le contrôle des compteurs identifie le seul CPU 11 à 2,08 s depuis le début de la mesure. Les onze autres avancent encore. Cette détection s’exécute sur l’hôte. La sonde UEFI n’a pas encore de surveillance autonome pendant le calcul. Le test ordinaire à pauses a duré 5,19 s, séparément de la charge continue.
