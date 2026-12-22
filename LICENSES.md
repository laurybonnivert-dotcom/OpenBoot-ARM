# Licences

Aucun code tiers intégré, aucune licence de publication choisie pour les composants OpenBoot. Conserver les avis et examiner les SPDX à chaque révision avant copie.

- [Windows-on-M1](audit/windows.md) annonce MIT. Contrôler pilotes et composants graphiques séparément.
- [m1n1](audit/m1n1.md) Asahi jusqu’à 1.9.9 sous MIT puis GPL-2.0-or-later. Ne pas présumer que des changements récents sont redistribuables sous MIT dans les forks.
- [Mu et NT](audit/nt.md) licences multiples selon composant. Linux sous GPL-2.0-only avec exceptions et licences propres aux fichiers. Étudier les interfaces séparément.
- [Autres projets](audit/others.md) inventaire préliminaire. Aucun droit de redistribution de Windows ou de firmware Apple présumé.

Le correctif port/t6040.patch adapte le commit e7061018d0b65523f45d36e0f0a7e47efd9279da de NT-for-ASi/m1n1_windows, Florian Klink, à la révision 57541fa9. Licence MIT conservée dans port/ASAHI-MIT.txt. Les sources et objets tiers restent locaux et exclus du dépôt de travail.

Les arbres Mu extraits conservent leurs licences et notices. Les tables J313 et les exécutables BaseTools restent dans build, hors Git. Lima 2.3.1 provient de https://github.com/lima-vm/lima/releases/tag/v2.3.1 et reste dans cache, hors Git. Aucune redistribution d’images ou de dépendances.

Le générateur de laboratoire adapte dans build les sources ASLC de la plateforme Mu 4ce521db avec leurs notices. Les tests compilent temporairement le décodeur MIT de m1n1_windows 57541fa9. Les fichiers tiers extraits et les images ne sont pas versionnés.

Unicorn 2.1.4 est un outil de test local. Le README du moteur indique GPLv2, le paquet Python annonce BSD et le fichier QEMU cacheinfo.c indique GPL version 2 ou ultérieure. Le script adapte la détection de cache et le contrôle de chemin dans la copie locale. Ninja 1.13.0 et son paquet Python indiquent Apache 2.0 dans la documentation du paquet. Aucune bibliothèque tierce n’est jointe au dépôt ni liée au firmware par ce banc.

La sonde EFI inclut à la compilation les en-têtes UEFI, Guid/Acpi.h et IndustryStandard/Acpi63.h de MdePkg dans MU_BASECORE. Les notices BSD-2-Clause-Patent sont conservées dans l’arbre de compilation local. Les en-têtes, le volume et l’application binaire restent hors Git.

QEMU 11.2.0 est sous GPLv2 dans son ensemble, avec licences propres aux composants. Son fichier LICENSE distingue le firmware EDK2, dont les notices figurent dans pc-bios/edk2-licenses.txt. libfdt de dtc 1.8.1 est proposé sous GPL ou BSD-2-Clause, pkgconf 3.0.11 conserve sa notice COPYING. Le script adapte uniquement le chemin de création du venv dans la copie locale de configure. Les archives, outils, images et binaires restent sur le SSD hors Git.

Les tests hv_sgi_pending_test.c et hv_vgic_redist_test.c utilisent le dépôt paulsmir/m1n1_windows 57541fa9 sous MIT. Les fichiers temporaires incluent sa licence. Les correspondances numériques du [Device Tree Asahi](audit/topology.md) proviennent des descriptions T604x proposées sous GPL-2.0+ ou MIT. Le pilote Linux irq-apple-aic.c sous GPL-2.0-or-later, les tests WatariBoot et les scénarios kvm-unit-tests ont été consultés sans incorporation de code.

Le laboratoire extrait hv_sgi_target.c et son en-tête de paulsmir/m1n1_windows 896c1cba (MIT) et les lie aux ELF de test ARM64. Les tests hv_vgic_diag sont compilés séparément pour 57541fa9 et 896c1cba. Chaque extraction conserve la licence du dépôt et les en-têtes SPDX. Ni les sources tierces ni les ELF ne sont ajoutés au dépôt. Le nouveau vecteur IRQ et le gestionnaire du banc sont propres à OpenBoot.
