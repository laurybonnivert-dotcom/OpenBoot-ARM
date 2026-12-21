# Vérification locale du 21 décembre 2026

Ce relevé remplace les incertitudes des premiers audits Web pour les seules révisions de revisions.txt. Les huit clones restent sans extraction. Le superprojet c507c8d impose 57541fa9 et 4ffc4744, différents des HEAD paulsmir. Les quatre dépendances Mu internes sont à résoudre sur ce dernier commit et non sur la branche principale.

## Divergence Git

| Paire | Ancêtre commun | Commits propres gauche / droite |
|---|---|---|
| paulsmir épinglé / NT | b79122508f | 385 / 247 |
| paulsmir épinglé / Asahi | faa73cd8c6 | 488 / 419 |
| NT / Asahi | 53f8ee9b54 | 112 / 181 |

Comptage par git rev-list --left-right --count. Pas de fusion. Les différences de licence restent à analyser par commit.

## Six fichiers

Dans NT 6dcca476 et Asahi 1c6e5d89, soc.h définit T6040, midr.h déclare les parties 0x54 et 0x55, chickens.c associe les cœurs au profil M4, smp.c traite T6040, pcie.c reconnaît apcie,t6040. Dans NT, le démarrage CPU partage CPU_START_OFF_T6031. Commits à examiner e706101 et 0f221fc. Aucun marqueur T6040 trouvé dans src du fork paulsmir épinglé. Les trois versions reconnaissent aic,3 dans aic.c, indice générique et non preuve de prise en charge complète.

## UEFI et pilotes

Aucun chemin T604XFamilyPkg dans les arbres Mu des deux HEAD ni dans 4ffc4744. Les familles visibles dans ce dernier sont T600X, T602X et T810X. NT aic_hal_ext d1ba279 contient encore des TODO sur IPI et routage multi-die. ans_driver 56cc395 contient un INF et un squelette PnP avec AddDevice, sans chemin de stockage opérationnel démontré. Ces branches sont distinctes des pilotes paulsmir.

## Compilation

Apple Clang 21 avec cible aarch64-linux-gnu. Les quatre objets aic, chickens, pcie et smp compilent dans chaque arbre. La référence paulsmir produit 204 objets après inclusion de drivers/apple-agx/shared du superprojet. Six cibles échouent, soit librust.a faute de Cargo et cinq conversions de ressources faute de llvm-objcopy. LLD manque aussi pour la liaison. Avertissements de compilation, dont extensions GNU, et règles groupées mal reconnues par le make système chez Asahi. Il ne s’agit pas de la référence Clang 22.1.8 reproductible demandée par l’amont.
