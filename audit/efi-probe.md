# Application UEFI de diagnostic ARM64

La sonde utilise les définitions UEFI et ACPI 6.3 des en-têtes MdePkg de la référence Mu de repli. Clang et LLD produisent une application EFI PE32+ AArch64 à base fixe. GenSec, GenFfs et GenFv la placent dans un volume de laboratoire de 64 Kio avec les tables T6040. Deux constructions indépendantes ont reproduit [les mêmes empreintes](efi-probe.sha256).

## Ce qui a été exécuté

Le banc vérifie le type PE, la machine, le sous-système EFI et la section exécutable. Il appelle directement EfiMain dans Unicorn. La pile est séparée du code et les données de test sont en lecture seule. La zone contenant les tables commence à 4 Gio pour détecter les troncatures de pointeurs. La table système, les entrées de configuration, le RSDP et la XSDT sont synthétiques. Les données MADT, PPTT et GTDT proviennent des compilations Mu contrôlées par empreinte.

La sonde localise le GUID ACPI 2.0, contrôle les deux sommes du RSDP, suit la XSDT et vérifie la présence et les sommes de contrôle des trois tables. Elle examine les 12 UID, les affinités, le distributeur et les plages de redistribueurs de la MADT. Le décodage détaillé de la PPTT et de la GTDT reste dans les contrôles Python.

| Scénario | Retour attendu et observé |
|---|---|
| J614sAP synthétique | EFI_SUCCESS |
| J313, UID répété, affinité ou plage GICR erronée | EFI_INCOMPATIBLE_VERSION |
| GUID absent | EFI_NOT_FOUND |
| Somme RSDP incorrecte | EFI_CRC_ERROR |
| Référence hors zone, entrée de taille nulle ou table dupliquée | EFI_COMPROMISED_DATA |

## Limites

La sonde est liée au plan mémoire artificiel du banc. Le volume contient deux fichiers de données et une application. Il n’a aucun chemin de démarrage. Aucun chargeur de firmware, service de démarrage, accès disque, appel Windows ou accès à un périphérique réel n’est exécuté. L’étape suivante est d’exercer la publication des tables par des composants UEFI dans une machine virtuelle isolée.
