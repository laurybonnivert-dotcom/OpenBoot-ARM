# Licences

Aucun code tiers intégré, aucune licence de publication choisie pour les composants OpenBoot. Conserver les avis et examiner les SPDX à chaque révision avant copie.

- [Windows-on-M1](audit/windows.md) annonce MIT. Contrôler pilotes et composants graphiques séparément.
- [m1n1](audit/m1n1.md) Asahi jusqu’à 1.9.9 sous MIT puis GPL-2.0-or-later. Ne pas présumer que des changements récents sont redistribuables sous MIT dans les forks.
- [Mu et NT](audit/nt.md) licences multiples selon composant. Linux sous GPL-2.0-only avec exceptions et licences propres aux fichiers. Étudier les interfaces séparément.
- [Autres projets](audit/others.md) inventaire préliminaire. Aucun droit de redistribution de Windows ou de firmware Apple présumé.

Le correctif port/t6040.patch adapte le commit e7061018d0b65523f45d36e0f0a7e47efd9279da de NT-for-ASi/m1n1_windows, Florian Klink, à la révision 57541fa9. Licence MIT conservée dans port/ASAHI-MIT.txt. Les sources et objets tiers restent locaux et exclus du dépôt de travail.

Les arbres Mu extraits conservent leurs licences et notices. Les tables J313 et les exécutables BaseTools restent dans build, hors Git. Lima 2.3.1 provient de https://github.com/lima-vm/lima/releases/tag/v2.3.1 et reste dans cache, hors Git. Aucune redistribution d’images ou de dépendances.

Le générateur de laboratoire adapte dans build les sources ASLC de la plateforme Mu 4ce521db avec leurs notices. Les tests compilent temporairement le décodeur MIT de m1n1_windows 57541fa9. Les fichiers tiers extraits et les images ne sont pas versionnés.
