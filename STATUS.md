# OpenBoot ARM · 22 décembre 2026

v0.2 en cours, premiers travaux v0.3. Les trois images m1n1 du profil release J313 sont compilées séparément. Deux compilations du prototype T6040 ont donné les mêmes images. 39 contrôles locaux et 23 tests en émulation ARM64 réussis. Aucun démarrage simulé ou physique. Aucun firmware Mu ou Windows déployé.

Le prototype ajoute la reconnaissance CPU, la sélection du décalage SMP et la définition UART. Le code Windows reste adapté au J313. Le prototype ne permet pas de lancer Windows sur le Mac. Aucun réglage de sécurité ou de démarrage modifié.

La révision Mu épinglée dépend d’un commit MU_BASECORE indisponible. Une référence antérieure séparée permet de poursuivre l’étude. Voir [le bilan technique](audit/port.md), [les essais](TESTS.md) et [la suite](TODO.md).

## Firmware UEFI J313 compilé

La compilation Linux ARM64 lancée depuis le Terminal a abouti sur Mu 4ce521db. Stuart a vérifié 97 images. La copie locale de J313_EFI.fd correspond au SHA-256 du journal de compilation. Les trois tables brutes MADT, PPTT et GTDT du firmware concordent octet par octet avec les références isolées. Voir [le rapport](audit/acpi.md).

Ce résultat valide la fabrication du firmware M1 de repli et ses données ACPI. Le démarrage de cet UEFI reste à démontrer. L’adaptation du firmware au M4 Pro reste à réaliser.

## Topologie T6040 en laboratoire

Le relevé J614sAP confirme les CPU matériels 0 à 7 et 10 à 13. Le modèle d’essai les associe à 12 vCPU contigus. La MADT et la PPTT générées pour trois clusters et le décodeur de redistribueurs ont été testés hors ligne. Cette variante n’est pas liée au démarrage m1n1. Les MPIDR matériels restent inconnus. Voir [le contrat de laboratoire](audit/topology.md).

## PCIe en laboratoire

Le sélecteur de descripteurs J614sAP compile en ELF AArch64 et sur l’hôte. Les 32 tests passent. Les relevés CPU et PCIe ont été relus et comparés aux fichiers de test. L’API du fork ne trouve toujours pas MU_BASECORE 636ae5d4. Aucune activation PCIe sur le Mac.

## Émulation ARM64

Quatre fonctions du binaire m1n1 et les routines du modèle de laboratoire ont été exécutées dans Unicorn. Le test met en évidence quatre mauvaises correspondances en indexation directe et confirme les douze correspondances avec conversion sur la table synthétique. Le contrôle des affinités inconnues reste isolé dans port. Aucune intégration dans le routage de l’hyperviseur.

## Interruptions entre vCPU

Le modèle de sélection SGI a passé quatre tests supplémentaires en émulation. Il sépare les identifiants invités et matériels, exclut les cœurs hors ligne et traite les diffusions. Le branchement à la file d’interruptions de m1n1 reste à étudier.

## Routage et acquittement

Les [tests en mémoire](audit/interrupts.md) confirment que le binaire du fork ne programme aucune affinité pour un AIC v3. Le décodage IROUTER et la mise en attente SGI expérimentale restent dans le laboratoire. Huit routines du prototype sont maintenant exécutées en émulation. Aucun changement de routage sur le Mac.

## Relations PCIe et stockage

Les deux ponts visibles ont été associés à leurs périphériques et aux nœuds DART par lecture de l’arbre macOS. Le stockage interne utilise un autre chemin, via SART v3. Les chemins spécialisés Wi-Fi et ANS du fork restent inadaptés au profil. Voir [le relevé](audit/iommu.md).

## Application UEFI compilée et exécutée en émulation

Le diagnostic PE32+ AArch64 lit le profil ACPI J614sAP depuis une table système synthétique et distingue le J313. Le volume de diagnostic est reproductible. Les étapes de chargement du firmware et de démarrage UEFI complet restent ouvertes. Voir [les résultats](audit/efi-probe.md).
