# Reprise d’une commande Mu après une double panne

Ce rapport décrit la [version avec arbitre fixe](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/tree/7b568934d88e723122df55db01bed85a1c1765c9). La [version suivante](arbiter.md) supprime cette dépendance au CPU 2 et modifie les délais de relève.

Le 23 décembre 2026, le CPU 2 a terminé la commande `fs2:\EFI\BOOT\OBPROBE.EFI sum 256` pendant un gel simultané des CPU 0 et 1. Le shell de Mu a répondu à `echo OB_REPRISE_OK` pendant que les deux CPU étaient toujours immobilisés. Les neuf autres cœurs ont continué à travailler.

## Mesures en émulation

Le [banc](../TESTS.md#command-recovery) envoie la commande une fois sur la console série. Il attend deux intervalles de progression et interrompt le CPU 0 au milieu du lot suivant. Les durées de retour à l’invite sont mesurées sur l’hôte à partir de cette interruption, calcul restant inclus. Le témoin reprend immédiatement au point de mesure. Le délai d’alerte est celui du compteur invité depuis la dernière progression observée par le successeur.

| Essai | Lots déjà publiés à la reprise | CPU du shell | Alerte | Retour à l’invite |
|---|---:|---:|---:|---:|
| Témoin | 256 | 0 | Aucune | 3,730 s |
| Gel du CPU 0 | 95 | 1 | 2,252 s | 4,012 s |
| Gel des CPU 0 et 1 | 101 | 2 | 2,253 s | 3,841 s |
| Double gel puis retour des deux CPU | 99 | 2 | 2,197 s | 3,832 s |
| Gel du CPU 0 et minuteur du CPU 1 muet | 107 | 2 | 2,143 s | 4,038 s |

Chaque essai a donné une seule fois **140 737 496 743 936**, la somme des entiers de 1 à 16 777 216. Lors du double gel, les CPU 3 à 11 ont publié ensemble 7 878 lots de 4 096 itérations et acquitté 574 interruptions de minuteur avant le retour de l’invite. Entre cette invite et celle qui suit la commande de contrôle, ils ont ajouté 2 285 lots et 166 interruptions. Le plus grand intervalle observé entre FIQ était de 280 ms pour ces neuf CPU, avec des pauses de 250 ms du banc hôte.

Le test compare séparément les compteurs de chaque travailleur à plusieurs instants et vérifie ses calculs. Il rejette un arrêt collectif et un intervalle entre FIQ d’au moins une seconde. Ces mesures attestent la progression aux points de contrôle. Elles ne garantissent pas la latence sur le matériel.

## Du gel à la reprise

1. La [sonde](../port/mu_command.h) lit les arguments transmis par Mu et réserve un point de retour avant le calcul privé. Le CPU 0 démarre un lot de 65 536 entiers par interruption du minuteur. Il écrit la somme dans deux cases en alternance et publie le numéro de lot par `stlr` après chaque lot entier.
2. Le banc vérifie la somme publiée et le résultat provisoire après 32 768 entiers supplémentaires. Pour le double gel, il immobilise les deux moteurs entre deux tranches du CPU 1. Il contrôle ensuite les pages et les compteurs des CPU figés. Le seul champ autorisé à changer sur la page du primaire est la décision.
3. Le [gestionnaire du CPU 2](../port/mu_command.S) publie seul la décision après acquittement de son interruption. Le CPU 0 termine normalement si tous les lots sont publiés. Après deux secondes sans progression, le CPU 1 est prioritaire s’il a également détecté la panne. Si son compteur d’interruptions reste inchangé pendant deux secondes, le CPU 2 le relit avant de prendre la relève. Ce contrôle couvre aussi un CPU 1 qui calcule encore sans réarmer son minuteur.
4. Le seul CPU désigné [restaure la pile de Mu](../port/mu_resume.S). Il lit le numéro de lot avec une barrière d’acquisition, vérifie la somme correspondante, recalcule le lot inachevé et termine les suivants sans relancer l’application. Le banc vérifie le CPU qui émet le résultat et celui qui dessert les invites.
5. Au retour tardif, le CPU 0 coupe son minuteur et attend en WFE à EL1. Le CPU 1 reprend ses calculs et ses interruptions. Le CPU 2 répond ensuite à `echo OB_CPU2_SEUL`. Aucun de ces retours ne réattribue la console.

## Sources et limites

Le profil de laboratoire reprend [la relève du shell](shell-failover.md) avec m1n1 `57541fa9` (profil T6040 avec retrait), Mu `4ce521db` et Unicorn 2.1.4. Les douze références amont suivies ont été revérifiées. La [spécification UEFI Shell 2.0](https://uefi.org/sites/default/files/resources/UEFI_Shell_Spec_2_0.pdf#page=62) et [ShellParameters.h](https://github.com/tianocore/edk2/blob/ebccdf3d224e8b5a690cc46876a37d1b3a2e5ec6/MdePkg/Include/Protocol/ShellParameters.h) décrivent les arguments. [UefiShellCEntryLib](https://github.com/tianocore/edk2/blob/ebccdf3d224e8b5a690cc46876a37d1b3a2e5ec6/ShellPkg/Library/UefiShellCEntryLib/UefiShellCEntryLib.c) ouvre le protocole avant d’appeler le programme C. Notre sonde utilise directement `HandleProtocol` sur sa propre image et contrôle les arguments de `sum`. Aucun import supplémentaire.

Cette variante exige un CPU 2 opérationnel, même pour la fin normale. Le gel testé survient après publication d’au moins un lot et avant attribution de la pile. Restent à tester la frontière de publication, la panne de l’arbitre et la perte du CPU choisi après la décision. Une commande qui conserve un verrou ou produit des écritures externes nécessite sa propre stratégie de reprise. Le CPU de démarrage de m1n1 reste inchangé. Un CPU figé reste ON et sa mémoire demeure réservée. Aucune validation physique.
