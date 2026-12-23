# Perte du propriétaire de la pile et reprise sous verrou

En émulation le 23 décembre 2026, le CPU 3 a repris la commande `sum 256` quand le CPU 2 est resté figé après le chargement du pointeur de pile de Mu. Les CPU 0 et 1 étaient déjà immobilisés. La commande a renvoyé une seule fois **140 737 496 743 936**, puis le shell a répondu à `echo OB_REPRISE_OK`.

La garantie s’arrête à la **validation finale**, avant le premier accès à la pile restaurée. Un simple délai ne permet pas de reprendre une pile déjà utilisée par du code C ou un service UEFI.

## Mesures du banc à douze cœurs

Les cinq essais commencent par un double gel à mi-lot. Le CPU 2 réserve la pile depuis son interruption. Le délai jusqu’à l’invite est mesuré sur l’hôte à partir du double gel initial et comprend la détection, la récupération et le calcul restant. Les refus du lecteur comptent ses tentatives depuis l’activation du verrou.

| Essai | Situation du CPU 2 | CPU du shell | Lots validés sur 256 | Retour à l’invite | Refus du CPU 4 |
|---|---|---:|---:|---:|---:|
| `lost` | Arrêt définitif juste après réservation | 3 | 108 | 7,908 s | 156 |
| `loststack` | Arrêt définitif juste après restauration de SP | 3 | 100 | 7,827 s | 158 |
| `revoked` | Retour après la première invite du CPU 3 | 3 | 104 | 7,836 s | 167 |
| `race` | Validation juste avant la tentative de révocation | 2 | 101 | 7,632 s | 168 |
| `committed` | Pause de 4,1 s après validation finale | 2 | 107 | 8,871 s | 188 |

« Définitif » signifie que le moteur du CPU 2 ne reçoit plus aucune tranche d’exécution jusqu’à la fin de l’essai. Le banc vérifie son compteur d’interruptions et son adresse d’exécution. Il ne le déclare pas arrêté au sens de PSCI.

Dans `loststack`, les CPU 4 à 11 ont achevé 14 405 lots de 4 096 itérations et acquitté 931 interruptions entre le premier gel et le retour de l’invite. Ils ont ajouté 2 135 lots et 144 interruptions jusqu’à la réponse du shell. L’écart maximal observé entre FIQ des travailleurs était de 275 ms, avec des pauses hôte de 250 ms. Le [test de relève](../tests/test_shell_failover.py) exige la progression des deux compteurs pour chaque travailleur, vérifie les sommes finales et rejette un arrêt collectif. Il ne mesure pas la latence du M4 Pro.

Sur les quinze scénarios de commande, le retour au shell, la somme et la lecture du CPU 4 ont été vérifiés quinze fois. L’écart maximal entre FIQ des travailleurs suivis, toutes configurations confondues, était de 281 ms lors de cette campagne.

## Attribution et validation de la pile

La [version précédente](arbiter.md) figeait son choix au premier échange atomique. Le nouveau [vecteur](../port/mu_command.S) et la [routine de retour](../port/mu_resume.S) utilisent le même mot de 64 bits à l’octet 144 de la page primaire. Pour un CPU de numéro *i*, le mot vaut zéro au départ, puis *17 + i* lors de la réservation et *1 + i* lors de la validation finale.

1. Le CPU 3 observe la même réservation des CPU 0, 1 ou 2 pendant au moins trois secondes invitées. Il peut alors tenter de la remplacer par sa propre réservation. Il n’y a pas de retour à zéro ni de seconde réattribution.
2. Pendant la restauration, les interruptions restent masquées et le minuteur est désactivé. Les registres proviennent de la page réservée. Même après `MOV SP, X10`, le code ne lit ni n’écrit la pile jusqu’à la validation par `CASAL`.
3. Si la révocation gagne, l’ancien propriétaire ne peut pas valider le retour vers Mu. Dans `revoked`, le CPU 2 observe la valeur finale 4 et rejoint WFE, minuteur coupé. Le banc interdit à ce moteur de lire ou écrire les 8 Kio autour de SP pendant son retour.
4. Si la validation gagne, la révocation échoue. Dans `race`, le CPU 3 attendait la valeur 19 et a trouvé 3. Dans `committed`, même une pause supérieure à trois secondes ne déclenche aucune réattribution.

## Verrou de la commande

La [sonde EFI](../port/mu_command.h) acquiert un verrou privé avant le calcul. Il protège la somme et l’identité de son auteur dans une page réservée. Le CPU 0 laisse un résultat invalide pendant la section critique. Le CPU 4 tente une lecture non bloquante à chaque interruption et poursuit son travail si le verrou est occupé.

Seul le retour validé peut faire passer le verrou directement du CPU 0 au propriétaire du shell. Le code contrôle l’état provisoire et la somme du dernier lot publié, recalcule le lot incomplet puis termine et vérifie le calcul. Il écrit le résultat et l’identité de son auteur avant de libérer le verrou. Le CPU 4 doit pouvoir acquérir ce même verrou, lire les deux valeurs exactes et le libérer. En cas d’incohérence, le résultat reste isolé. Le test vérifie les écritures des candidats, les refus et la lecture finale.

## Sources et limites

- Le [verrou EFI d’EDK II](https://github.com/tianocore/edk2/blob/ebccdf3d224e8b5a690cc46876a37d1b3a2e5ec6/MdePkg/Library/UefiLib/UefiLib.c) repose sur la priorité TPL. La sonde ne modifie aucun verrou des services de Mu. Les [mutex robustes POSIX](https://man7.org/linux/man-pages/man3/pthread_mutexattr_setrobust.3.html) et la [remise en cohérence](https://man7.org/linux/man-pages/man3/pthread_mutex_consistent.3.html) fournissent un point de comparaison pour la vérification des données avant remise à disposition. Aucun de ces mécanismes externes n’est importé.
- Les douze références amont suivies sont stables. Le [profil](../BUILD.md#build-command) conserve m1n1 `57541fa9`, Mu `4ce521db` et Unicorn 2.1.4 avec LSE. Comme dans les [tests PSCI](psci-parallel.md), le banc sérialise chaque instruction atomique d’arbitrage de la pile entre les moteurs. Les gels sont injectés hors de cette sérialisation. Les décisions et le verrou de résultat sont exécutés par le code invité.
- Restent ouverts la perte du CPU 3 pendant le secours, une panne après validation finale, un service qui détient son propre verrou et les opérations avec effets externes. Le code ne migre pas le processeur de démarrage de m1n1. Aucun essai physique.

[Reproduire les scénarios](../TESTS.md#command-recovery) · [Lire les assertions](../tests/test_command_recovery.py)
