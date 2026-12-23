# Relève du shell sans arbitre permanent

Ce rapport décrit la [première réservation irrévocable](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/tree/ab9477a4f14927437df262556a650981031bfbdd). La [version suivante](lock-recovery.md) distingue la réservation, le chargement de SP et la validation finale.

Le 23 décembre 2026, sur douze cœurs émulés, Mu a rendu l’invite sur le CPU 3 après la perte simultanée des CPU 0, 1 et 2. Le CPU 0 a également terminé seul quand le CPU 2 était le seul cœur figé. Ces essais utilisent la [commande de calcul](command-recovery.md) qui sauvegarde sa progression par lots.

## Résultats

La [campagne](../TESTS.md#command-recovery) interrompt le calcul au milieu d’un lot après deux intervalles de progression. Dans chacun des cinq essais, un seul lancement de `sum 256` a produit un seul résultat de **140 737 496 743 936**. Le shell a ensuite répondu à `echo OB_REPRISE_OK`.

| Panne simulée | CPU du shell | Lots conservés à la reprise | Retour à l’invite | Cœurs suivis | Lots de travail / interruptions |
|---|---:|---:|---:|---|---:|
| CPU 2 seul | 0 | 256 à la fin normale | 3,163 s | 1 et 3 à 11 | 7 090 / 512 |
| CPU 0, 1 et 2 ensemble | 3 | 100 | 5,690 s | 4 à 11 | 10 413 / 712 |
| CPU 0 et 1, puis CPU 2 suspendu avant la réservation | 3 | 99 | 5,697 s | 4 à 11 | 10 252 / 801 |
| CPU 0 et 1, puis CPU 2 suspendu après la réservation | 2 | 99 | 6,816 s | 3 à 11 | 13 632 / 1 077 |
| CPU 0 et 1, puis CPU 2 suspendu après restauration de SP | 2 | 92 | 7,036 s | 3 à 11 | 13 654 / 1 063 |

La durée hôte entre le premier gel et le retour de l’invite inclut le calcul restant. Les deux dernières colonnes couvrent ce même intervalle. Chaque travailleur a progressé et reçu ses interruptions. Le plus grand écart entre FIQ pour ces travailleurs sur les cinq essais était de 280 ms. Le banc espace les tranches secondaires de 250 ms. Les lots des travailleurs comptent 4 096 itérations, ceux de la commande 65 536 entiers. Les temps dépendent de la charge hôte.

Sur la même version, les cinq scénarios initiaux ont donné les résultats attendus. La double panne a rendu l’invite sur le CPU 2 en 4,859 s avec 95 lots validés. Le CPU 2 a également terminé le calcul lorsque le CPU 1 a cessé de réarmer son minuteur. Le témoin et le gel simple ont conservé le CPU 0 et désigné le CPU 1 respectivement.

## Qui peut reprendre la pile

Dans la [version initiale](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/7b568934d88e723122df55db01bed85a1c1765c9/port/mu_command.S), le CPU 2 décidait même de la fin normale. Le [vecteur actuel](../port/mu_command.S) permet au CPU 0 de réserver la pile dès que tous les lots sont publiés. Les CPU 1, 2 et 3 peuvent se porter candidats après respectivement 2, 3 et 4 secondes sans nouveau lot du CPU 0. Le seuil commun d’alerte reste de 2 secondes. L’échelonnement laisse la priorité au CPU 1 et ajoute environ une seconde d’attente au CPU 2 par rapport à la première variante.

Après acquittement de son interruption, chaque candidat relit le dernier numéro de lot. Une instruction AArch64 `CASAL` tente de remplacer zéro par le numéro de CPU augmenté de un dans la page du primaire à l’octet 144. Seul le gagnant peut restaurer la pile. Un secondaire perdant reprend ses interruptions et son calcul. Le CPU 0 revenu tardivement vérifie la décision dans la [routine de retour](../port/mu_resume.S) avant de toucher la pile.

- Dans `before`, le banc suspend le CPU 2 juste avant `CASAL`. Le CPU 3 lit zéro et écrit 4. Quand le CPU 2 revient, sa propre instruction lit 4 et échoue. Son calcul secondaire reste vérifié en fin d’essai.
- Dans `after`, le banc suspend le CPU 2 pendant 2,1 secondes juste après la réservation, avant la restauration. Le CPU 3 continue à travailler au-delà de son délai de candidature. La valeur 3 reste inchangée et le CPU 2 termine la commande à son retour.

- Dans `stack`, la suspension de 2,1 s suit immédiatement l’instruction `MOV SP, X10`. Le banc vérifie que SP correspond au pointeur sauvegardé, que les interruptions sont masquées et que le minuteur est désactivé. Les 128 octets observés à partir de SP sont identiques avant et après la pause. La console reste silencieuse pendant cette pause et les neuf autres travailleurs progressent.

## Reproduction et limites

Le [test](../tests/test_command_recovery.py) contrôle l’opcode et les trois opérandes avant la réservation, la valeur précédente et le propriétaire après, puis le CPU qui imprime le résultat et dessert les invites. Les suspensions ont lieu en dehors du verrou hôte. Comme pour les [appels PSCI simultanés](psci-parallel.md), les moteurs Unicorn partagent la RAM sans garantie d’atomicité entre moteurs. Le banc sérialise uniquement l’instruction de réservation. Il ne choisit pas son résultat. Les gels simultanés sont injectés entre deux tranches des moteurs concernés.

Le profil reprend m1n1 `57541fa9`, Mu `4ce521db` et Unicorn 2.1.4 avec LSE. Les douze références suivies sont stables après une seconde vérification de Linux Asahi. Les [opérations LSE de Linux](https://github.com/torvalds/linux/blob/be3ef4e8a41c3cd987d83a4e04f1c26d1aeec347/arch/arm64/include/asm/atomic_lse.h) utilisent la comparaison et l’échange atomiques. Notre test reprend le principe de [sérialisation local](../tests/psci_overlap.py) et vérifie aussi le perdant après un retour tardif. Aucun code tiers ajouté.

Une perte **définitive** après réservation bloque encore le shell. Réattribuer la pile sur simple expiration du délai risquerait de laisser deux cœurs utiliser le même contexte. Avant toute réattribution, il faut démontrer que l’ancien propriétaire ne peut plus accéder à la pile. Les essais ne couvrent ni un verrou de service UEFI, ni des écritures externes à rejouer, ni le démarrage physique. Les fonctions de gestion m1n1 liées au CPU 0 ne migrent pas.
