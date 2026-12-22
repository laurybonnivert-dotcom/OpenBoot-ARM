# Mu 4ce521db · essai de fabrication des tables J313

La source de repli et les révisions d’audit/mu-pre-ans.txt sont extraites par git archive dans un nouveau dossier. 17 emplacements sont peuplés, soit la racine, sept gitlinks directs et neuf emplacements secondaires. Les sous-modules supplémentaires de test et de cryptographie sous libspdm ne sont pas inclus. La révision manquante de la plateforme principale reste distincte.

Les 13 exécutables C de BaseTools ont été produits pour macOS ARM64. Clang compile les trois fichiers ASLC originaux en ELF AArch64 isolés. Les sept constantes PCD sont extraites directement des inclusions DSC pour le profil GIC. Cette procédure ne reproduit pas tout le prétraitement Stuart. Les sections de données sont extraites avec llvm-objcopy, contrôlées et dotées de leur somme de contrôle ACPI.

| Table | Octets | Constat sur les données compilées |
|---|---:|---|
| MADT | 744 | 8 GICC activés, GICv3, redistribueurs à 0xf10000000 sur 1 Mio, adresse conservée au-delà de 32 bits |
| PPTT | 256 | Un paquet, deux clusters, huit feuilles avec les UID attendus |
| GTDT | 104 | Interruptions des temporisateurs physique non sécurisé et virtuel à 17 et 18 |

GenSec, GenFfs et GenFv produisent deux fichiers FFS dans un volume de laboratoire de 65 536 octets. VolInfo l’a relu. Le contrôle Python vérifie l’en-tête du volume, sa somme et la présence unique des trois tables. Le volume ne contient aucun code de démarrage. Il ne faut ni le flasher ni le présenter à un chargeur. Les résultats décrivent un invité J313 uniquement.

La VM Lima 2.3.1 utilise VZ, Ubuntu 24.04 ARM64, 4 vCPU, 5 Gio de mémoire et un disque virtuel de 24 Gio maximum, sans partage de dossiers. Archive Darwin ARM64 contrôlée par le SHA-256 publié dans les métadonnées de la version GitHub, 79d2b6c357cfd1c4a93ead440d7f545c5b5e159d1c2090c4a2b418cfa4198bc1. Les clés locales de la VM sont exclues de Git. La création a écrit les fichiers de configuration. L’inspection macOS échoue sur la lecture de l’identifiant de session de démarrage dans l’environnement de l’agent. Ni le démarrage Linux ni les commandes invitées ne sont validés.

## Contrôle du firmware J313 après compilation Linux · 22 décembre 2026

Le lancement depuis le Terminal macOS a permis de démarrer la VM de compilation Ubuntu. Stuart signale le succès du profil RELEASE_CLANGPDB et la vérification de 97 images PE/COFF. Le fichier J313_EFI.fd contient 30 965 760 octets. Son empreinte SHA-256 sur le SSD correspond à celle calculée dans l’invité Linux.

```text
05ff7b323099356e60f9b04de32220da1c26a482160a23814c45d01c6f70de8c
```

Le contrôle a repéré le volume à l’offset 0x8000, vérifié la somme de son en-tête puis décompressé la section guidée LZMA EE4E5898-3914-4259-9D6E-DC7BD79403CF. Les trois tables brutes décrites plus haut apparaissent chacune une fois dans les données décompressées. La comparaison porte sur les fichiers .raw avant calcul du champ de somme ACPI. Les copies .aml du volume de laboratoire ont ce champ renseigné.

La VM a exécuté les outils de compilation. Aucun démarrage du firmware J313 ou de Windows n’a été testé. Le fichier FD, les copies de tables et les journaux restent dans build, hors Git.
