# Windows PE ARM64 depuis Mu en émulation

Le 24 décembre 2026, le premier CPU émulé atteint le point d’entrée de `ntoskrnl.exe`. Le test s’arrête avant l’exécution du premier bloc du noyau. Il ne valide ni le shell Windows PE, ni le démarrage physique, ni les pilotes du M4 Pro.

## Firmware

Les douze références amont ont été contrôlées. La fabrication conserve [Mu 4ce521db](https://github.com/paulsmir/apple_silicon_platforms_mu/tree/4ce521db34e2af49f22d3a2dd0e0004a40fad680), le profil [m1n1 57541fa9](https://github.com/paulsmir/m1n1_windows/tree/57541fa9930776f68beefdf5470b7ac2a25faf73) et [ses empreintes de laboratoire](t6040-multi.sha256).

La surcouche `--uart --gic42` configure GICD à `0x5000000000`, GICR à `0x5100000000` et ITS à `0x5200000000`. La fenêtre ADT utilise `0x5300000000` et GICC de compatibilité `0x5400000000`. Le banc observe 101 accès GICR et aucun accès GICC jusqu’aux trois ouvertures. La présence d’une adresse ITS ne prouve pas sa prise en charge.

Lima n’a pas pu lire l’identifiant de session de démarrage. La compilation a utilisé une copie jetable du disque Ubuntu ARM64 de référence, hors réseau, avec [QEMU TCG en démarrage Linux direct](https://www.qemu.org/docs/master/system/linuxboot.html), trois CPU et 4 Gio. Le [script invité](../scripts/mu-guest.sh) a vérifié les sources et la surcouche avant `stuart_build` en RELEASE CLANGPDB, LLVM 18. Le transfert s’est fait par archives et volumes virtuels distincts. La somme obtenue dans l’invité correspond au [FD récupéré](mu42.sha256). Une seconde construction indépendante reste à faire.

Le banc compare le FD entier à la RAM avant le transfert, décompresse le volume pour contrôler la MADT et compare les tables installées par DXE. Il n’appelle pas `relocate_lab` pour ce profil. Le site assisté de lecture de `ID_AA64MMFR0_EL1` passe de `+0x12284` à `+0x1227c`. Le firmware dérive encore du J313. Le modèle Apple et la gestion du temps restent assistés.

## Média et comparaison

Le [complément WinPE Microsoft](https://learn.microsoft.com/en-us/windows-hardware/get-started/adk-install) 10.1.26100.9457 a fourni le média ARM64 en-US. Les données ont été extraites localement après comparaison des tailles et empreintes des paquets avec le manifeste. Le WIM de démarrage est Microsoft Windows PE ARM64 26100.1, index 1. Les 89 fichiers reprennent le répertoire Media avec `winpe.wim` sous `sources/boot.wim`. Seules les [empreintes de contrôle](winpe.sha256) sont publiées.

Le [lanceur amont](https://github.com/paulsmir/apple_silicon_platforms_mu/blob/4ce521db34e2af49f22d3a2dd0e0004a40fad680/Silicon/Apple/AppleSiliconPkg/Application/BootLaunchApp/BootLaunchApp.c) documente un retour précoce `EFI_INVALID_PARAMETER`. Le banc laisse Mu lancer automatiquement le chemin de secours après EndOfDxe. Aucun script de démarrage ni sonde EFI sur ce disque.

Le [constructeur local](../scripts/mu_media.py) conserve le média en mémoire. La FAT32 de 512 Mio utilise des grappes de 4 Kio, deux FAT et des noms longs. Le contrôle indépendant en lecture seule par `fsck_msdos` et la réextraction du chargeur et du WIM ont validé le volume. La [GPT UEFI](https://uefi.org/specs/UEFI/2.10_A/05_GUID_Partition_Table_Format.html) ajoute un MBR protecteur, une partition système EFI au LBA 2048 et les copies des entrées et en-têtes avec CRC32. L’ensemble occupe 514 Mio. Le chemin de Mu inclut alors `HD(1,GPT,…)`, comme le prévoit la [détection GPT d’EDK2](https://github.com/tianocore/edk2/blob/master/MdeModulePkg/Universal/Disk/PartitionDxe/Gpt.c).

Le même chargeur atteint son entrée sur les deux disques. Sans GPT, il renvoie `EFI_INVALID_PARAMETER` avant toute ouverture observée du BCD. Avec GPT, le journal série confirme les ouvertures du BCD, de `boot.wim` et de `boot.sdi`. Cet écart ne suffit pas à attribuer le refus à une fonction interne de Microsoft.

## Preuves du transfert

Le [test](../tests/test_mu_efi.py) recoupe le chemin, le RVA du PE32+ ARM64, la première instruction, le niveau EL1h et les arguments UEFI. Il alloue la mémoire derrière la fenêtre basse puis complète la RAM avant le tampon vidéo. Les premiers essais ont révélé des écritures sans mémoire physique émulée à `0x10000000` puis `0x854000000`. Les tables de traduction de m1n1 restent actives.

Pour le WIM épinglé, le mode `--kernel` compare le SHA-256 des 64 octets à chaque entrée avec celui des octets extraits des sections PE de référence. Les fichiers proviennent de l’index 1 du WIM, sous `Windows/System32`.

| Image de référence | RVA d’entrée | SHA-256 du fichier |
|---|---|---|
| `Boot/winload.efi` | `0x74c8` | `fedb4903ee4c4d9654a578b5e73b9740ccca0abc4337f4f11fa7fa3319aafbe1` |
| `ntoskrnl.exe` | `0xa5f7a0` | `d4b87433d6a49ef09ccfc1d76745635d039dfccecfa11e9b4832328c1406e3a7` |

Le banc observe le retour de `ExitBootServices` dans `winload.efi` avec le statut zéro. Pour le premier bloc en adresse haute, il suit TTBR1_EL1 avec des pages de 4 Kio et 47 bits virtuels, puis vérifie les octets à l’adresse physique invitée. Deux adresses virtuelles différentes ont désigné `0x853a5f7a0`. La vérification identifie le code observé et ne valide pas une chaîne de confiance Secure Boot.

[Résultats](../TESTS.md#winpe) · [Reproduction](../BUILD.md#winpe-build) · [Travail restant](../TODO.md)
