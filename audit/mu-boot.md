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

## Profil recompilé et réservations des douze cœurs · 22 décembre 2026

Le relevé macOS filtré associe les UID logiques 8 à 11 aux noms cpu10 à cpu13. Les douze noms correspondent au champ cpu-id. L’ancienne simulation nommait les nœuds selon leur UID logique. Compter jusqu’à douze avec cette hypothèse aurait encore laissé cpu12 et cpu13 hors de la boucle de réservation. Les noms observés sous macOS restent à comparer à ceux transmis par m1n1.

Le générateur [mu_profile.py](../scripts/mu_profile.py) cible cinq fichiers de Mu 4ce521db. Il ajuste les deux déclarations de chaque compteur dans le DSC, ajoute CLU2 et les UID 8 à 11 dans la DSDT, réutilise la génération MADT et PPTT sur le plan invité 36 bits et traduit les indices de PrePi en suffixes de nœuds ADT. Les sources générées restent dans build. Les [empreintes](mu-profile.sha256) correspondent aux cinq fichiers effectivement compilés sous Linux. Stuart a vérifié 97 images. Le FD obtenu fait 30 965 760 octets. Son SHA-256 mesuré dans la VM puis sur le disque externe est `50adc1f69f11e00fb760388126b07d75bda396d37ec918fc33a75ee60180e516`.

Dans les deux essais à douze entrées, chaque nœud synthétique reçoit une propriété cpm-impl-reg avec une base distincte et une taille de 16 Kio. Le banc lit les descripteurs de ressources HOB à l’adresse fournie par DXE. Il vérifie qu’une réservation couvre exactement la plage attendue et qu’aucun descripteur de RAM disponible ne la recouvre.

| FD exécuté sur un Cortex-A57 émulé | Entrées GICC | Réservations CPU observées | Sonde EFI |
|---|---:|---|---|
| J313 original | 8 | Hors essai, ADT sans réservations CPU | Écart attendu |
| J313 avec tables remplacées en RAM | 12 | 8, les quatre dernières restent en RAM disponible | Succès |
| Profil recompilé depuis les sources | 12 | 12, dont cpu10, cpu11, cpu12 et cpu13 | Succès |

La troisième exécution charge directement le FD produit par Stuart. Les quatre tables actives DSDT, MADT, PPTT et GTDT correspondent octet par octet aux attentes du banc. Le shell charge la sonde EFI sur le disque en RAM. La console ConIn renvoie encore Not Found. Les réservations constituent des données d’essai, sans lien avec les adresses physiques du Mac. Le plan mémoire, les périphériques, le nom de plateforme et le SMBIOS restent issus du J313. Le test ne démarre pas les onze CPU secondaires.

### Comparaison et provenance

- [Mu 4ce521db](https://github.com/paulsmir/apple_silicon_platforms_mu/tree/4ce521db34e2af49f22d3a2dd0e0004a40fad680/Silicon/Apple) fournit les sources de base et le contrôle de présence des nœuds. T602X annonce déjà douze cœurs mais sa boucle est également contiguë. Le [fork NT](https://github.com/NT-for-ASi/apple_silicon_platforms_mu/tree/861dcc490c564bd362197fdd7c30fcf4f7cafd15/Silicon/Apple/T810XFamilyPkg) conserve huit cœurs. Aucun test dédié aux noms discontinus trouvé dans ces sources. Les licences et gitlinks restent ceux de [Mu de repli](mu-pre-ans.txt), dont MU_BASECORE dcb182ec pour PiHob.h.
- [SMP Asahi](https://asahilinux.org/docs/hw/cpu/smp/) et [protocole de démarrage](https://github.com/AsahiLinux/docs/blob/main/docs/fw/macho-boot-protocol.md) distinguent le rôle des nœuds CPU et le passage de l’ADT. Les numéros du profil viennent du relevé local. Aucun registre matériel n’est programmé.
- Le contrôle Git en ligne par scripts/upstream-status.py échoue en résolution DNS. Le contrôle complémentaire par l’API GitHub confirme les douze références de [veille](upstream-refs.txt). Le commit MU_BASECORE 636ae5d4 reste introuvable dans les deux dépôts interrogés, avec réponse 422. Aucun changement de révision de fabrication.
