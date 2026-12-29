# Première commande xHCI sous Mu · 29 décembre 2026

## Périmètre

Le [test ARM64](../tests/test_hv_xhci.py) exécute m1n1, le FD Mu 42 bits et une [sonde UEFI](../port/xhci_probe.h) dans le banc GICv3. Il vérifie le transfert d’une commande No-Op par la mémoire de l’invité et le retour de son événement par interruption. Le transfert s’arrête au shell Mu. Le [test du clavier Windows PE](winpe-hid.md) utilise toujours QEMU virt et EDK2.

## Sources et décisions

- La [DSDT de Mu](https://github.com/paulsmir/apple_silicon_platforms_mu/blob/4ce521db34e2af49f22d3a2dd0e0004a40fad680/Platform/MacBookAirMid2020Pkg/AcpiTables/DSDT.asl) annonce XHC1 à `0x502280000` sur 1 Mio avec une interruption de niveau 857. Le test vérifie l’empreinte de la DSDT active, les ressources et le retour de `_STA`. Les données décrivent le profil émulé dérivé de J313. Le routage physique du M4 Pro reste inconnu.
- Les [routes m1n1](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_irq_routes.c) réservent déjà 857. Le premier essai de liaison dynamique 601 vers 857 a échoué avant l’entrée dans Mu. Le [profil séparé](../port/lab_xhci.patch) vérifie que les recherches par numéro AIC et par INTID désignent la même entrée de niveau. Il reprend la route statique 857 vers 857. Le profil de référence conserve 601 vers 89.
- Comparaison du [contrôleur QEMU](https://github.com/qemu/qemu/blob/master/hw/usb/hcd-xhci.c) et de [son test qtest](https://github.com/qemu/qemu/blob/master/tests/qtest/usb-hcd-xhci-test.c) avec les fichiers de l’archive locale [11.2.0](qemu-deps.sha256). Le premier traite les interruptions, les anneaux et le réarmement ERDP. Le second programme la table ERST et les adresses des files depuis le client. Le [modèle Python](../scripts/mu_xhci.py) reprend ce principe dans un périmètre réduit, sans exécuter QEMU ni copier son code.
- Contrôle amont du 29 décembre, dix références stables. Les évolutions d’AsahiLinux/m1n1 et de WatariBoot restent à examiner. Aucune révision de fabrication modifiée.

## Chemin vérifié

1. m1n1 ajoute une page de 16 Kio en identité au deuxième étage. Le moteur redirige ses accès vers le modèle virtuel. Aucun accès au contrôleur de la machine hôte.
2. Mu enregistre le gestionnaire du SPI 857. La sonde réinitialise le contrôleur et programme les adresses 64 bits de la file de commandes, de la table ERST et du segment d’événements. Seuls les accès de 32 bits du scénario sont acceptés.
3. Le contrôleur lit la commande de type 23, écrit l’événement de type 33 et positionne les indicateurs. La sonde vérifie le pointeur et le code de réussite avant d’autoriser l’IRQ. Le banc observe l’IRQ AIC simulée, les registres de liste et les acquittements ICC dans m1n1.
4. Mu traite le minuteur 17 puis le SPI 857. Le gestionnaire efface les indicateurs, avance ERDP, libère EHB et termine l’interruption. Le scénario masqué attend volontairement le délai de la sonde sans lecture AIC. Les trois cas doivent rendre la main au shell.

## Limites

Seul le début de la plage ACPI est modélisé. Le DMA est limité à la dernière banque de 256 Mio de RAM émulée. Un segment d’événements, seize emplacements de commande sans chaînage et un seul interrupteur sont pris en charge. La saturation provoque un refus explicite. Les onze secondaires du test de simultanéité exécutent les sondes ARM64 du banc GICv3, sans démarrage de Windows sur ces cœurs.

À développer ensuite, la connexion et la remise à zéro d’un port, les commandes Enable Slot et Address Device, les descripteurs sur EP0, puis les rapports du clavier HID. Le profil NT continue à déclarer XHC1 absent jusqu’à ce que le pilote Windows puisse l’initialiser.
