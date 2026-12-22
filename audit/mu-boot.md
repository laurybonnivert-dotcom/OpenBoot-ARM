# Premier shell Mu en émulation · 22 décembre 2026

Le FD J313 de repli entre dans PrePi à partir de son en-tête ARM64, active la MMU, décompresse le volume, lance DXE et le gestionnaire de démarrage puis exécute le shell UEFI 2.2. Une application ARM64 chargée depuis le disque FAT16 répond par EFI Serial I/O. La capture du framebuffer montre la sortie de ver, le diagnostic et le retour à l'invite.

## Ce qui a été exécuté

Le banc charge uniquement le FD dont l'empreinte est publiée dans [l'audit de compilation](acpi.md). Un Cortex-A57 Unicorn 2.1.4 exécute le code à EL1 non sécurisé. SCR_EL3.NS et RW et HCR_EL2.RW décrivent l'état d'entrée AArch64. Le mode normal de traduction reste actif. Lors des essais préparatoires, sans cette initialisation, le premier changement de SCTLR déclenchait une faute de prélecture. La suite exige SCTLR_EL1.M et une base TTBR0_EL1 renseignée.

Le premier essai utilise le FD d'origine. Le deuxième reconstruit en RAM les données du volume LZMA. Les deux fichiers FFS des tables changent. La DSDT reçoit CLU2 et les UID 8 à 11. Les longueurs des deux parents AML sont recalculées. La MADT et la PPTT proviennent des fichiers de laboratoire contrôlés par empreinte. Les adresses GICD, GICR et ITS suivent le plan invité 36 bits de Mu. Un fichier PAD complète l'extension d'une page. Les exécutables du firmware restent ceux du M1. Ces offsets et cet AML dépendent strictement de la compilation épinglée.

| Mesure | J313 témoin | Variante de laboratoire |
|---|---:|---:|
| GICC / clusters décrits | 8 / 2 | 12 / 3 |
| DSDT en octets | 1696 | 1882 |
| MADT en octets | 744 | 1064 |
| PPTT en octets | 256 | 356 |
| GTDT en octets | 104 | 104 |
| Verdict de la même sonde | OB_MU_ACPI_MISMATCH | OB_MU_ACPI_12_OK |

La sonde utilise la table système fournie par le shell. Elle contrôle les sommes, les GICC, leurs affinités synthétiques et la plage de redirection. En parallèle, Python repart de l'adresse RSDP annoncée par Mu, suit XSDT, FADT et X_DSDT en mémoire et compare les tables actives aux octets attendus. La DSDT témoin est contrôlée par somme et nombre de processeurs. La commande ver et la sonde passent par startup.nsh dans FS2. ConIn signale Not Found et l'essai de saisie par UART est resté sans réponse.

## Limites matérielles

Un seul CPU exécute Mu. Le contrôleur GIC est une plage mémoire avec GICD_TYPER initialisé. Les interruptions physiques, les temporisateurs réels, la couche EL2 de m1n1 et le démarrage des douze cœurs sont hors de cet essai. Les sept scénarios QEMU restent indépendants. La fenêtre basse et le framebuffer sont des allocations de laboratoire. PCI est vide. Aucun accès aux disques ou registres du Mac.

Le code PrePi conserve PcdCoreCount égal à huit. Le journal confirme qu'il ne consulte que cpu0 à cpu7 malgré les douze nœuds de l'ADT synthétique. Celui-ci n'inclut ni cpm-impl-reg ni les réservations réelles d'iBoot. Un paquet Mu T6040 compilé depuis les sources devra les traiter avant un essai physique. Le numéro de modèle SMBIOS et l'UART virtuel restent ceux du J313. Le test ne démontre ni le démarrage matériel ni celui de Windows.

## Sources et réutilisation

- [windows-on-m1](https://github.com/paulsmir/windows-on-m1/tree/c507c8d00f6617a47814d6ce76a798342e3279f7) fournit le plan invité et tests/test_guest_layout_generation.py. Le banc reprend le plan contrôlé et ajoute une exécution réelle des instructions du FD dans Unicorn.
- [Mu de repli](https://github.com/paulsmir/apple_silicon_platforms_mu/tree/4ce521db34e2af49f22d3a2dd0e0004a40fad680) fournit PrePi, AdtParser, AppleDTLib, PreloadedRamdisk, MemoryInitPeiLib, AcpiPlatformDxe et la DSDT. Le dépôt [NT-for-ASi](https://github.com/NT-for-ASi/apple_silicon_platforms_mu) reste une référence distincte. Aucune mise à jour des dépendances de fabrication.
- [UEFI PI 1.9](https://uefi.org/specs/PI/1.9/V3_Design_Discussion.html) décrit les fichiers FFS. [ACPI 6.5](https://uefi.org/specs/ACPI/6.5/08_Processor_Configuration_and_Control.html) décrit les liens entre UID de processeurs et MADT.
- [QEMU virt](https://github.com/qemu/qemu/blob/master/docs/system/arm/virt.rst) conserve le banc de référence EDK2. Le plan Apple à adresses fixes est émulé séparément. Le générateur FAT16 et la sonde ACPI existants servent aux deux familles d'essais.
- Le contrôle scripts/upstream-status.py a rencontré une erreur de résolution DNS GitHub. Vérifier de nouveau les références, la visibilité privée et develop avant synchronisation. Les résultats décrivent les révisions locales.
