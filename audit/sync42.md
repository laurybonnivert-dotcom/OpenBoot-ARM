# Rendez-vous mémoire et adresses du vGIC T6040

Le 24 décembre 2026, deux expériences distinctes utilisent les [mêmes images m1n1](t6040-sync42.sha256), reproduites deux fois. La première utilise un invité EL1 minimal. La seconde démarre Mu depuis hv_init et hv_start. [Procédure](../BUILD.md#sync42-build) et [résultats](../TESTS.md#sync42).

## Une entrée dans l’invité par cœur

Dans le [banc précédent](memory-vgic.md), Python rappelait chaque fonction de changement de page après chaque sortie. Ici le banc arme une fenêtre de laboratoire de 16 Kio et démarre les douze moteurs une seule fois. La [sonde](../port/window_guest.S) écrit puis lit les douze cellules avec publication STLR et acquisition LDAR. Elle demande ensuite le rendez-vous par SMC.

Le [gestionnaire de m1n1](../port/lab_sync.h) ignore cette fonction privée hors du profil armé. Les deux pages et l’adresse intermédiaire sont fixes et ne viennent jamais des registres de l’invité.

1. À son entrée en EL2, chaque cœur retire son propre bit du masque et confirme sa sortie pour la génération suivante.
2. Le primaire attend les douze confirmations et le masque vide. Il appelle ensuite hv_rendezvous avant de retirer la traduction. Ici, les CPU coopèrent déjà et hv_rendezvous n’a aucune IPI à envoyer.
3. Chaque cœur exécute la séquence DSB, TLBI, DSB, ISB de m1n1 et publie sa confirmation. Le primaire installe la nouvelle traduction puis libère la génération. Chaque cœur rétablit son bit et reprend en EL1.
4. Si le primaire épuise son budget, les participants restent arrêtés en EL2, y compris le retardataire. L’ancienne traduction reste en place si un arrêt manque. Si une invalidation manque, la traduction reste absente. La reprise après cette mise à l’arrêt reste à concevoir.

Le [test](../tests/test_window_auto.py) sérialise uniquement les instructions LDCLRAL et LDSETAL sur le masque entre moteurs Unicorn. Le code ARM modifie lui-même les bits. Le délai de test est un nombre d’itérations, sans équivalence garantie en temps réel. Un premier essai à un million d’itérations a expiré avant l’injection prévue en phase deux. Avec un budget commun de 50 millions, les cinq répétitions ont atteint les phases attendues. La génération n’est jamais publiée après expiration.

L’hypothèse d’un primaire actif et de participants fixes reste nécessaire. L’expérience ne force pas la sortie d’un invité arbitraire et ne couvre ni les caches physiques, ni une panne du coordinateur, ni une traduction de Mu modifiée à chaud pendant les IRQ.

## Un seul plan d’adresses dans l’essai Mu

| Fenêtre | Adresse intermédiaire | Contrôle |
|---|---|---|
| GICD | `0x5000000000` | Initialisation, priorités et activation par Mu via les exceptions EL2 |
| GICR | `0x5100000000` | Douze trames de 128 Kio, affinité, numéro de processeur et bit Last |
| ITS | `0x5200000000` | Identifiant et base de la MADT, sans livraison MSI |
| ADT | `0x5300000000` | Fenêtre existante conservée |
| GICC | `0x5400000000` | Interface de compatibilité GICv2 choisie pour le pilote de Mu |

Le nom « 42 bits » désigne le plan T6040 de m1n1. Le modèle de processeur du banc conserve sa largeur de traduction de 44 bits. Les adresses de l’ancien profil 36 bits ne donnent plus d’accès matériel direct. La [sonde EFI](../port/acpi_probe.c) part de la MADT active. Le [gestionnaire EL2](../port/lab_typer.h) utilise le décodeur de trames de m1n1 et les registres de ses redistributeurs. La sonde lit GICR_TYPER pour chaque CPU et vérifie que le bit Last apparaît uniquement sur la dernière trame. Les anciennes et nouvelles variantes sont testées séparément.

### Ce qui a été compilé

Le [générateur Mu](../scripts/mu_profile.py) aligne les constantes du pilote, la carte MMIO de PrePi et la MADT. La lecture de la base des redistributeurs emploie explicitement FixedPcdGet64. La [compilation isolée](../tests/test_gic42.py) de cette MADT et la reconstruction du volume ACPI reproduisent les [empreintes T6040](t6040-acpi.sha256). Les sondes EFI et m1n1 ont été recompilés.

La VM Lima de compilation n’a pas pu lire l’identifiant de session de démarrage de macOS. Le nouveau FD complet reste à construire depuis les sources. Le [repli en mémoire](../scripts/mu_high.py) vérifie le SHA du FD UART existant, les instructions de chargement des adresses et la MADT, puis adapte uniquement sa copie dans la RAM émulée avant la première instruction. Le fichier FD d’origine ne change pas. Deux lectures d’identifiants CPU restent assistées. L’essai utilise le CPU 0 pour Mu et onze sondes secondaires déjà admises pour les scénarios simultanés.

## Suite vers Windows PE

Reproduire le profil depuis les sources Mu, tester les interfaces système GICv3 et les opérations GICR au-delà de la découverte, puis vérifier le routage sous charge après PSCI. Préparer un disque virtuel pour le média ARM64 et tracer le chargement du gestionnaire EFI. Le support FAT16 de 8 Mio contient la sonde de laboratoire. Aucun chargeur Windows exécuté et aucun essai de démarrage physique.

## Sources et choix

Les douze références amont ont été revérifiées. Aucun changement de révision, de dépendance ou de licence. Les contrôles ordinaires restent hors ligne.

- [m1n1_windows 57541fa9](https://github.com/paulsmir/m1n1_windows/tree/57541fa9930776f68beefdf5470b7ac2a25faf73/src) et [travaux antérieurs sur le rendez-vous](hv-rendezvous.md). Le nouveau profil conserve le rendez-vous de m1n1 et le décodeur de trames du vGIC. Il ajoute les confirmations avant et après le retrait.
- [Mu 4ce521db](https://github.com/paulsmir/apple_silicon_platforms_mu/tree/4ce521db34e2af49f22d3a2dd0e0004a40fad680/Silicon/Apple/T810XFamilyPkg) et [pilote ArmGicV2Dxe bd785032](https://github.com/microsoft/mu_silicon_arm_tiano/tree/bd7850321a762c1eb2f0a3b11bcac0265c863741/ArmPkg/Drivers/ArmGicDxe). Les sources locales épinglées déterminent les registres et les constantes. La [documentation KVM du vGICv3](https://docs.kernel.org/virt/kvm/devices/arm-vgic-v3.html) sert de comparaison pour les plages de découverte GICR.
