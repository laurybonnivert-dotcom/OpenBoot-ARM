# Project Mu et pilotes NT pour Apple Silicon

Mise à jour après clonage : voir local.md pour les vérifications locales qui remplacent les constats Web initiaux.

Relevé documentaire du 21 décembre 2026. Les pages GitHub consultées concernent les branches par défaut. Les commits des sous-modules de windows-on-m1 doivent être vérifiés séparément avant compilation. Aucun essai de firmware dans cet audit.

## Comparaison des plateformes

| Dépôt | Branche | Commits affichés | MU_BASECORE | mu_feature_debugger |
| --- | --- | ---: | --- | --- |
| [NT-for-ASi](https://github.com/NT-for-ASi/apple_silicon_platforms_mu) | main | 386 | ba9f76c16f0f170d233f25ffb52e6ab66d7873c2 | cf5dadb |
| [paulsmir](https://github.com/paulsmir/apple_silicon_platforms_mu) | main | 402 | dcb182ecc8a20aaf191cfe97fabd31e21e02af01 | cf5dadb |

Le nombre de commits ne mesure pas la divergence. Comparer les deux arbres à leur ancêtre commun après acquisition. Les deux README décrivent un démarrage USB avec contournements, la création du RAMDisk et un blocage à la transition vers le noyau. Ce texte partagé ne suffit pas pour juger la version intégrée à windows-on-m1.

**Risque de mélange des dépendances.** Les manifestes [NT](https://github.com/NT-for-ASi/apple_silicon_platforms_mu/blob/main/.gitmodules) et [paulsmir](https://github.com/paulsmir/apple_silicon_platforms_mu/blob/main/.gitmodules) déclarent sept sous-modules chacun. Quatre sources changent.

| Chemin | NT-for-ASi, dépôt Microsoft | paulsmir, branche dans apple_silicon_platforms_mu |
| --- | --- | --- |
| MU_BASECORE | mu_basecore | dep/MU_BASECORE-j313 |
| Common/MU | mu_plus | dep/mu_plus-j313 |
| Common/TIANO | mu_tiano_plus | dep/Common-TIANO-j313 |
| Common/MU_OEM_SAMPLE | mu_oem_sample | dep/Common-MU_OEM_SAMPLE-j313 |

Les URL Microsoft restent communes pour Silicon/ARM/TIANO, Common/MU_DFCI et mu_feature_debugger. Relever les objets Git de mode 160000 pour chaque version. Conserver les SHA du parent, éviter les mises à jour avec --remote et vérifier les dépendances imbriquées avant de lancer leurs outils.

Les fichiers Python [NT](https://github.com/NT-for-ASi/apple_silicon_platforms_mu/blob/main/pip-requirements.txt) et [paulsmir](https://github.com/paulsmir/apple_silicon_platforms_mu/blob/main/pip-requirements.txt) demandent les mêmes versions directes de edk2-pytool-library (0.21.8), edk2-pytool-extensions (0.27.6), edk2-basetools (0.1.39), antlr4-python3-runtime (4.11.1), pefile (~=2023.2.7), xmlschema (3.3.1), regex (2024.5.15) et pygount (1.8.0). Les dépendances transitives restent à figer.

## Possibilités de réutilisation

Le [site NT](https://nt-for-asi.github.io/) annonce encore un projet non installable. Sur [M1 T8103](https://nt-for-asi.github.io/feature-support/m1/), NT signale une lecture partielle de l’arbre Apple, un SMP fragile, un pilote UEFI AIC opérationnel avec extension HAL Windows inachevée, un stockage NVMe en chantier et un affichage via iBoot sans accélération AGX. Ces déclarations concernent NT uniquement.

Les deux firmwares décrivent des chemins AIC et vGIC. Pour la première référence, identifier l’option utilisée par la révision J313, comparer les tables ACPI au contrôleur présenté à Windows et isoler le code commun de lecture de l’arbre matériel. Les tables et adresses J313 ne sont pas validées pour J614s. La consultation du sous-arbre Silicon/Apple a échoué. L’absence de T604XFamilyPkg reste **non vérifiée**.

La branche main des [pilotes](https://github.com/NT-for-ASi/apple_silicon_nt_drivers) affiche trois commits et le seul README. Les arbres [aic_hal_ext](https://github.com/NT-for-ASi/apple_silicon_nt_drivers/tree/aic_hal_ext) et [ans_driver](https://github.com/NT-for-ASi/apple_silicon_nt_drivers/tree/ans_driver) sont restés inaccessibles via les pages et l’API consultées. Après récupération, vérifier les références distantes, les fichiers de projet ARM64, INF, sources, identifiants ACPI et en-têtes de licence. Aucun binaire validé.

## Licences

Les README Mu indiquent MIT ou BSD-2-Clause par défaut, avec des exceptions cumulant la GPL. Le manifeste Python NT porte BSD-2-Clause-Patent. Le README des pilotes prévoit MIT par défaut et GPLv2 pour les dérivés Linux concernés. Conserver les notices, examiner chaque fichier et chaque dépendance avant toute reprise ou redistribution.
