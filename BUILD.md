# Compilation locale

Depuis /Volumes/VM:IA/OpenBoot-ARM sur macOS ARM64 avec Xcode, Git et Python 3.

```sh
. scripts/env.sh
sh scripts/build.sh
sh scripts/test.sh
```

Apple Clang 21 compile port/profile.c en objets ELF AArch64 et COFF Windows ARM64 sans bibliothèque système cible. Seule la bibliothèque Mach-O de test est liée et chargée sur macOS. Les résultats restent dans build. Les variables de cache sont locales au shell.

Python 3.14 refuse venv sur ce chemin à cause du séparateur deux-points. Un environnement auxiliaire a été créé via `/usr/bin/python3 -m venv --without-pip .venv` avec Python 3.9.6. Utiliser directement .venv/bin/python sans activation. Les tests utilisent python3 et la bibliothèque standard. Ne pas ajouter le chemin du volume à PATH. Pour les outils qui le nécessitent, prévoir un alias par lien temporaire sans deux-points et vérifier les chemins résolus.

## Référence J313

`sh scripts/fetch.sh` tente les clones HTTPS sans extraction, contrôle les deux gitlinks du superprojet et compare les HEAD. Les clones existants sont conservés sans mise à jour. Le script ne récupère pas les dépendances récursives. Il faut d’abord contrôler les révisions selon [l’audit](audit/windows.md), y compris les quatre dépendances Mu divergentes. Les HEAD ne remplacent pas les versions épinglées.

Le clonage échoue avant la compilation. Clang Homebrew 22.1.8, LLD, Rust avec cible aarch64-unknown-none-softfloat, dtc et Python 3.10–3.12 restent à préparer pour cette référence. Vérifier séparément le conteneur Linux ARM de Mu. Ne pas utiliser de cible de déploiement.

## Mise à jour après récupération des huit dépôts

Le blocage du premier clonage décrit plus haut est levé. Depuis la racine, sh scripts/compare-build.sh compare les historiques locaux et compile quatre objets NT et Asahi. sh scripts/reference.sh -k all tente la référence paulsmir dans un nouveau dossier build/ref.*. Ces essais utilisent Apple Clang. Les diagnostics sont résumés dans audit/local.md.

sh scripts/deps.sh télécharge rust-fatfs, Rust 1.89.0 avec Cargo, bibliothèques hôte et cible et outils LLVM, ainsi que les trois crates du verrou. Version de travail choisie pour essai. Les archives restent dans cache/dist, sans installation. SHA-256 comparés aux fichiers du distributeur pour Rust et au Cargo.lock pour les crates. Script vérifié syntaxiquement, transfert non testé au-delà du blocage DNS. Après inspection, préparer les outils hors ligne, intégrer fatfs à sa révision, puis ajuster TOOLCHAIN et LLDDIR avant la prochaine liaison.

## 22 décembre 2026 · procédure actualisée

Après téléchargement par scripts/deps.sh, exécuter une seule fois sh scripts/tools.sh si cache/toolchain est absent. Les cinq archives vérifiées sont extraites localement. Les anciens blocages de compilation ci-dessus sont levés pour la cible par défaut.

Lancer sh scripts/reference.sh all puis sh scripts/verify-reference.sh build/ref.XXXXXX en reprenant le répertoire indiqué sur la première ligne. Les empreintes de contrôle concernent uniquement cette chaîne locale. Les images ne sont pas destinées à être déployées.

Apple Clang 21, Rust et Cargo 1.89.0, outils LLVM Rust 20.1.7 et rust-lld en mode GNU. Dépendances locales avec Cargo --frozen, gitlink rust-fatfs 4eccb50d et trois crates avec empreintes. Le Makefile active les fonctions Rust instables, ici limitées à la crate rust. Un lien éphémère sous /tmp évite le séparateur de chemins dans VM:IA. Tous les objets restent sur le volume externe. Les avertissements de compilation incluent les durées de vie de fatfs, des comparaisons signées et des extensions GNU. Pas d’équivalence démontrée avec la chaîne amont Clang 22.1.8.

## Essais v0.3 du 22 décembre

Depuis la racine, avec les clones et outils décrits ci-dessus, exécuter les commandes suivantes. Chaque construction utilise un répertoire neuf et affiche son chemin en première ligne.

```sh
sh scripts/j313.sh
sh scripts/reference.sh t6040-lab
python3 -B scripts/contract.py
python3 -B tests/test_contract.py
```

Pour vérifier les images, adapter les chemins dans `python3 -B scripts/check-images.py build/j313.ml1Lef build/ref.Kk25Pv`. Le script de vérification cible les instructions émises par le compilateur local. Les logs J313 et les dossiers de compilation doivent rester ensemble.

La commande sh scripts/mu-sources.sh tente la récupération des dépendances directes épinglées et signale tout manque par un code non nul. Avec l’argument pre-ans elle examine séparément 4ce521db. Aucune compilation UEFI ni installation effectuée.

## Mu · essai macOS et Linux ARM64

Depuis la racine, python3 -B scripts/mu-tree.py --fetch peuple le cache Git et extrait la plateforme de repli dans un dossier neuf. Sans --fetch le script reste hors ligne. Utiliser le chemin affiché à la place de build/mu.anrejl4x.

```sh
sh scripts/acpi-volume.sh build/mu.anrejl4x
python3 -B tests/test_acpi.py build/madt.kfPDGn
```

Remplacer le second chemin par le dossier affiché par la première commande. Pour le firmware complet, bash scripts/linux-build.sh depuis Terminal utilise l’instance mu déjà configurée sur le SSD. Le script démarre Ubuntu, transfère une nouvelle extraction par SSH et lance les installations apt et pip dans l’invité seulement. Le script invité compile BaseTools en natif et tente Stuart sur les sources préassemblées, sans stuart_setup sur les archives Git. Le résultat attendu est build/linux.*/J313_EFI.fd, contrôlé par SHA-256. Cette voie a abouti depuis le Terminal macOS sur la référence Mu 4ce521db. Voir [le contrôle du résultat](audit/acpi.md). Pour arrêter la VM après utilisation, exécuter sh scripts/lab-vm.sh stop mu. Aucun déploiement.

## Topologie invitée expérimentale

Depuis la racine, `python3 -B scripts/topology.py --probe` relit uniquement les propriétés CPU sélectionnées sur le J614sAP. Le test hors ligne utilise tests/j614s-cpus.json. Lancer `sh scripts/test-lab.sh build/mu.anrejl4x` en remplaçant le dernier argument par l’arbre de repli assemblé. La commande construit les volumes de test J313 et T6040 séparément. Pour le second seul, utiliser `sh scripts/acpi-volume.sh build/mu.anrejl4x t6040-lab`. Les fichiers .fv sont non amorçables.

Pour vérifier le sélecteur PCIe seul, exécuter `python3 -B tests/test_pcie.py`. Le test lit les objets Git des deux clones NT et Asahi sans accès réseau. Sur le Mac de référence, `python3 -B scripts/pcie_probe.py | diff -u tests/j614s-apcie0.json -` permet de comparer le relevé actuel.

## Émulation des fonctions ARM64

Sur le Mac de laboratoire avec CMake, Clang, Python 3 et les outils LLVM de Rust déjà préparés, lancer une première fois `sh scripts/build-emulator.sh`. Le script récupère Unicorn 2.1.4 et Ninja 1.13.0 si nécessaire et construit uniquement la cible AArch64 dans cache. Aucun paquet système installé. Deux adaptations locales permettent le nom de volume avec deux-points sous Ninja et le repli de détection de cache sur macOS. Le binaire précompilé avait déclenché SIGILL lors de cette détection.

Une fois les dépendances disponibles, la suite fonctionne hors ligne. Remplacer les chemins par ceux de la référence Mu de repli et de la compilation `sh scripts/reference.sh t6040-lab`.

```sh
. scripts/env.sh
sh scripts/test-lab.sh build/mu.anrejl4x build/ref.Kk25Pv
```

Sans second paramètre, la suite conserve les 61 contrôles sans Unicorn. Pour limiter l’essai aux dix-huit tests ARM64, utiliser `python3 -B tests/test_arm64.py build/ref.Kk25Pv build/t6040-acpi.DP66fR -v` avec le dossier des tables expérimentales. Les empreintes de m1n1.bin et madt.aml ainsi que les offsets des symboles servent à rejeter un autre profil.

Pour comparer le profil PCIe et stockage sur le Mac de référence uniquement, lancer `python3 -B scripts/iommu_probe.py | diff -u tests/j614s-iommu.json -`. Le test reproductible `python3 -B tests/test_iommu.py` utilise le relevé versionné et le clone local, sans interroger le Mac.

## Sonde UEFI ARM64

La suite complète à deux paramètres construit aussi la sonde et vérifie le volume. Pour reproduire cette partie seule après les deux commandes acpi-volume.sh, remplacer les chemins par les dossiers obtenus.

```sh
. scripts/env.sh
app=$(sh scripts/efi-probe.sh build/mu.anrejl4x build/t6040-acpi.DP66fR)
(cd "$(dirname "$app")" && shasum -a 256 -c ../../audit/efi-probe.sha256)
python3 -B tests/test_efi.py "$app" build/madt.ZSyYCI build/t6040-acpi.DP66fR -v
```

La commande ne fabrique aucun support de démarrage. Les fichiers restent dans un nouveau dossier build/efi-probe.*. La [sonde](audit/efi-probe.md) dépend du plan mémoire de la simulation.

## Démarrage EDK2 générique sous QEMU

Prérequis de la construction testée sur macOS ARM64 : outils de développement Apple, Python 3.13 sous /opt/homebrew/bin, GLib et ses fichiers pkg-config sous /opt/homebrew/lib/pkgconfig, Ninja déjà préparé par scripts/build-emulator.sh. Le script de compilation utilise pkgconf 3.0.11, libfdt de dtc 1.8.1 et QEMU 11.2.0. Les [empreintes des entrées](audit/qemu-deps.sha256) sont vérifiées avant extraction. Pour la première collecte uniquement, utiliser `sh scripts/build-qemu.sh --fetch`. Les sources et la compilation sont placées dans cache/qemu-lab. Un lien temporaire évite le séparateur de chemin du volume dans le venv. La commande sans option utilise le cache local.

```sh
. scripts/env.sh
sh scripts/build-qemu.sh
OB_QEMU=1 sh scripts/test-lab.sh build/mu.anrejl4x build/ref.Kk25Pv
```

Adapter les deux dossiers aux compilations disponibles. Pour les trois scénarios seuls, exécuter `python3 -B scripts/qemu-acpi.py build/mu.anrejl4x build/t6040-acpi.DP66fR`. Les journaux, l’application et le disque virtuel restent dans le nouveau dossier build/qemu.*. Les copies du firmware et des variables de test sont temporaires. Le banc n’exige ni Lima ni accès aux disques bruts. Voir [le protocole](audit/qemu.md).

## Démarrage multicœur PSCI dans QEMU

La suite avec OB_QEMU=1 lance également les quatre VM sans disque de scripts/qemu-smp.py. Pour les exécuter seules après la compilation des tables, lancer `python3 -B scripts/qemu-smp.py build/t6040-acpi.DP66fR` depuis la racine avec scripts/env.sh chargé. Chaque essai dispose de 15 secondes. Les trois programmes ELF, les objets et les quatre journaux restent dans build/smp.*. Ces ELF utilisent exclusivement le plan mémoire de la machine QEMU virt.

## Contrôle des projets existants

Depuis la racine après chargement de scripts/env.sh, lancer `python3 -B scripts/upstream-status.py` pour interroger GitHub en lecture seule. La commande renvoie 0 si les références concordent, 1 si une référence a changé ou disparu et 2 en cas d’erreur réseau ou Git. Elle ne modifie aucun clone. Actualiser audit/upstream-refs.txt après examen manuel, indépendamment des révisions de compilation.

Pour rejouer les cinq essais C des révisions 57541fa9 et 896c1cba, utiliser `python3 -B tests/test_upstream_irq.py -v`. Git doit disposer des deux commits dans upstream/paulsmir/m1n1_windows. Contrôler leur présence avec `git -C upstream/paulsmir/m1n1_windows cat-file -t 896c1cba5723694f5f20952a03e8a2bed79a55ca` et la même commande pour 57541fa9930776f68beefdf5470b7ac2a25faf73. Un clone complet récent inclut la branche hv/vgic-psci-robust. En cas d’objet absent, arrêter la compilation et vérifier les références en ligne avant toute collecte.

scripts/irq_sources.py extrait les fichiers revus et la licence depuis les objets locaux. Aucun script tiers n’est lancé. Pour Unicorn et QEMU, le compilateur lie port/sgi.c à hv_sgi_target.c avec HV_SGI_TARGET_HOST_TEST pour employer les types de stdint.h. L’extraction reste dans build. Les deux bancs utilisent la même révision épinglée, indépendamment de la branche active du clone. Le binaire de référence m1n1 reste inchangé.

## Shell Mu sur un CPU émulé

Utiliser le FD J313 de repli intact et les dépendances du laboratoire ARM64. Les noms des répertoires varient selon la compilation. Depuis la racine du dépôt, adapter les trois chemins puis lancer la suite complète.

```sh
. scripts/env.sh
OB_QEMU=1 OB_MU_FD=build/linux.BGpRRr/J313_EFI.fd sh scripts/test-lab.sh build/mu.anrejl4x build/ref.Kk25Pv
```

Sans OB_MU_FD le banc Mu est ignoré. Pour le lancer séparément, utiliser `python3 -B scripts/mu_boot.py ARBRE_MU J313_EFI.fd TABLES_J313 TABLES_T6040` avec les deux répertoires produits par scripts/acpi-volume.sh. Chaque essai a 30 secondes pour obtenir la réponse série. Les fichiers BMP et les journaux sont conservés dans le nouveau répertoire build/mu-boot.*. Les deux profils utilisent le même disque FAT16 en RAM. La variante de firmware reste exclusivement en mémoire. Voir [le rapport](audit/mu-boot.md).

## Profil Mu compilé à douze cœurs

Depuis la racine, la commande suivante réutilise la VM mu en cours d’exécution, la compilation Linux du témoin J313 et son environnement Python. Adapter les deux chemins au besoin. Elle écrit cinq sources dans un répertoire neuf et reconstruit dans une copie du projet Linux sans reprendre son répertoire Build. Aucun accès à une partition du Mac.

```sh
bash scripts/mu-rebuild.sh build/mu.anrejl4x build/linux.BGpRRr
```

Le script vérifie les sources du témoin, les fichiers transférés et l’empreinte du résultat. Le dossier affiché contient J614s-lab.fd et guest.log. Pour rejouer les essais sur les deux FD contrôlés, adapter le chemin du profil et exécuter les commandes suivantes.

```sh
. scripts/env.sh
OB_QEMU=1 OB_MU_FD=build/linux.BGpRRr/J313_EFI.fd \
OB_MU_SOURCE=build/mu-profile.t1wnxj4c/J614s-lab.fd \
sh scripts/test-lab.sh build/mu.anrejl4x build/ref.Kk25Pv
```

Les deux empreintes du [banc Mu](audit/mu-boot.md) sont épinglées. Une reconstruction différente exige une nouvelle comparaison des sources, de l’environnement et du FD avant exécution. La reproductibilité binaire du nouveau profil reste à mesurer. Sans OB_MU_SOURCE, seuls le témoin et sa variante en RAM démarrent. Les journaux, les images de compilation et les copies des sources restent exclus de Git.

## Sonde PSCI de Mu

Reconstruire la variante locale avec `sh scripts/build-emulator.sh --el2` même si une version précédente existe. L’ancienne boucle ne transmettait que les abandons de données. Le script reconnaît les deux versions de la modification locale et refuse une source inconnue. La [procédure PSCI](TESTS.md#smc-el2) compile automatiquement la variante `--psci` de la sonde avec ArmCallSmc de MU_BASECORE dcb182ec. Pour contrôler uniquement la compilation, lancer `sh scripts/mu_probe.sh build/mu.anrejl4x --psci` en remplaçant le chemin local. La variante sans option conserve le diagnostic ACPI seul.

## Profil de récupération SMP

Depuis la racine après chargement de `scripts/env.sh`, lancer `sh scripts/reference.sh t6040-smp` dans les mêmes conditions que pour le témoin `t6040-stop`. Conserver les deux répertoires distincts. Comparer les images avec [les empreintes SMP](audit/t6040-smp.sha256) avant les [essais](TESTS.md#smp-recovery). La variante `sh scripts/mu_probe.sh build/mu.anrejl4x --recovery` ajoute cinq demandes en échec avant le lancement du CPU 11. Adapter le chemin local. La suite compile cette variante automatiquement.

## Profil de surveillance ON_PENDING

Après chargement de `scripts/env.sh`, lancer `sh scripts/reference.sh t6040-pending` depuis la racine. Le script reprend les modifications du profil t6040-smp dans un nouveau répertoire. Comparer les images avec [les empreintes de référence](audit/t6040-pending.sha256). La [suite](TESTS.md#pending-mu) construit automatiquement la sonde `--parallel` avec le même ArmCallSmc que le témoin. Les moteurs Unicorn utilisent des pages anonymes partagées entre fils du même processus.

## Profil à onze secondaires et primaire actif

Avec l’environnement chargé depuis la racine, lancer `sh scripts/reference.sh t6040-active`. Conserver les constructions témoins. Comparer les images du nouveau répertoire aux [empreintes du profil](audit/t6040-active.sha256). Le script applique le correctif après t6040-pending, puis compile le contrôle d’entrée EL2. Les [essais](TESTS.md#active-mu) compilent automatiquement la variante `--active` de la sonde. Le banc utilise douze moteurs Unicorn dans le même processus, avec les pages communes du test précédent.

## J614s avec retrait après autorisation

Depuis la racine, charger `. scripts/env.sh` et lancer `sh scripts/reference.sh t6040-halt`. Le script reprend le profil t6040-active dans un répertoire neuf puis ajoute les contrôles d’arrêt. Deux constructions indépendantes donnent les mêmes [empreintes](audit/t6040-halt.sha256) pour m1n1.bin et m1n1.macho.

Les [essais du profil](TESTS.md#halt-mu) construisent la sonde EFI avec `--halt` ou `--load`. La seconde option lie la boucle AArch64 de [mu_load.S](port/mu_load.S). Les deux variantes utilisent le même FD de laboratoire et s’exécutent uniquement dans le banc Unicorn.

## Variante de rendez-vous ciblé

Après chargement de `. scripts/env.sh`, lancer `OB_RENDEZVOUS=1 sh scripts/reference.sh t6040-halt`. Conserver le répertoire de la première ligne et vérifier les [empreintes](audit/t6040-rendezvous.sha256). Les adresses utilisées par les [tests dédiés](tests/test_rendezvous_el2.py) diffèrent de celles de t6040-halt sans option. Utiliser uniquement le profil combiné pour ces tests.

## Quarantaine après expiration d’un rendez-vous obligatoire

La [variante de laboratoire](port/rendezvous_quarantine.patch) se construit dans une copie séparée, après les correctifs de retrait et de rendez-vous. Elle exige les deux options explicites. Depuis la racine du dépôt, exécuter les commandes suivantes puis reprendre le chemin affiché en première ligne pour [les tests](TESTS.md#mu-rendezvous).

```sh
. scripts/env.sh
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 sh scripts/reference.sh t6040-halt
```

Deux constructions indépendantes, `build/ref.KOyU1g` et `build/ref.cg6txY`, concordent avec les [empreintes de contrôle](audit/t6040-quarantine.sha256). Le binaire de cette variante doit rester dans le banc d’émulation.

## Profil PSCI parallèle et interruptions retardées

Après les correctifs de rendez-vous et de quarantaine, ajouter la troisième option pour produire le [profil de concurrence](audit/psci-parallel.md). Les trois options restent désactivées par défaut. Les répertoires locaux `build/ref.UQFPH7` et `build/ref.nSSNdj` ont donné les mêmes [empreintes](audit/t6040-parallel.sha256).

```sh
. scripts/env.sh
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 sh scripts/reference.sh t6040-halt
```

Conserver le chemin de la première ligne pour [les tests](TESTS.md#psci-parallel). Garder également les sources de cette construction pour le test natif.

## Commandes SMP en cours

Après chargement de `scripts/env.sh`, construire le profil optionnel avec les quatre options. Elles sont désactivées par défaut.

```sh
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 sh scripts/reference.sh t6040-halt
```

Conserver le dossier indiqué sur la première ligne. Les deux constructions indépendantes ont produit les mêmes [empreintes](audit/t6040-inflight.sha256) pour le binaire et le Mach-O. Les [essais](TESTS.md#psci-inflight) utilisent également les sources de la construction.

## Rendez-vous avec des absents dans deux états

Le profil `OB_RV_MIXED` exige les quatre options précédentes. Les cinq restent désactivées par défaut. Depuis la racine du dépôt, après chargement de `scripts/env.sh`, lancer la commande suivante.

```sh
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 OB_RV_MIXED=1 sh scripts/reference.sh t6040-halt
```

Conserver le chemin de la première ligne. Les deux images de chaque construction ont les mêmes [empreintes](audit/t6040-mixed.sha256). Le [relais AICv3](port/aic_relay.c) est compilé séparément par le test ARM64 avec la référence t6040-lab. Il ne fait pas partie du profil OB_RV_MIXED seul.

<a name="relay-build"></a>

## Relais AICv3 dans m1n1

Le profil expérimental ajoute une sixième option à la construction précédente. Les autres profils restent inchangés.

```sh
. scripts/env.sh
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 OB_RV_MIXED=1 OB_AIC_RELAY=1 sh scripts/reference.sh t6040-halt
```

Le premier chemin affiché est le répertoire de référence. Deux compilations indépendantes ont produit les mêmes [empreintes du binaire et du Mach-O](audit/t6040-relay.sha256). Les [tests du relais](TESTS.md#aic-relay) utilisent Unicorn EL2, Mu 4ce521db assemblé et le FD J614s de laboratoire avec UART. Le test construit la sonde par `sh scripts/mu_probe.sh "$mu" --irq` et la place dans le disque émulé. Aucune image à installer.

<a name="hv-irq-build"></a>

## IRQ de hv_start à Mu sur un moteur

Le [profil expérimental](audit/interrupts.md#hv-irq) ajoute OB_HV_IRQ au profil OB_AIC_RELAY. Le moteur --irq est installé séparément dans cache/uc-irq. Le script contrôle l’archive Unicorn 2.1.4 et les trois fichiers ARM64 avant de les étendre. Les variantes uc-lab et uc-el2 restent disponibles.

```sh
. scripts/env.sh
sh scripts/build-emulator.sh --irq
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 \
    OB_RV_MIXED=1 OB_AIC_RELAY=1 OB_HV_IRQ=1 sh scripts/reference.sh t6040-halt
```

Conserver le chemin de la première ligne de reference.sh. Les deux constructions indépendantes correspondent aux [empreintes épinglées](audit/t6040-hv-irq.sha256). Les [trois essais](TESTS.md#hv-irq) compilent automatiquement la sonde Mu avec --irq ou --irq-delay. Les adresses de laboratoire et la route fictive ne conviennent pas à un déploiement sur le Mac.

<a name="hv-timer-build"></a>

## Minuteur et vGIC depuis hv_init

Ce profil de laboratoire ajoute `OB_HV_TIMER=1` à la [variante IRQ](#hv-irq-build). Il utilise une copie distincte d’Unicorn dans `cache/uc-timer` et conserve les trois moteurs précédents.

```sh
. scripts/env.sh
sh scripts/build-emulator.sh --timer
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 \
    OB_RV_MIXED=1 OB_AIC_RELAY=1 OB_HV_IRQ=1 OB_HV_TIMER=1 \
    sh scripts/reference.sh t6040-halt
```

Utiliser le dossier indiqué en première ligne par `reference.sh` comme référence pour [les cinq scénarios](TESTS.md#hv-timer). Deux constructions distinctes ont donné les mêmes [empreintes](audit/t6040-timer.sha256). Le test assemble la [sonde secondaire](port/timer_guest.S) avec Clang et extrait sa section de code avec le `llvm-objcopy` local du projet. Les piles, le contrôleur et les adresses de laboratoire ne conviennent pas au démarrage physique.

## Charge avec admission PSCI et minuteurs

La [même image m1n1](#hv-timer-build) convient aux deux tests. Relancer `sh scripts/build-emulator.sh --timer` pour prendre en compte le contrôle des échéances dans les boucles de calcul. Le [test en charge](TESTS.md#psci-timer) compile automatiquement la sonde `--timer-load` avec la bibliothèque ArmSmcLib vérifiée et la routine de [calcul EL1](port/mu_load.S). Les autres modes de la sonde conservent leurs options de compilation.

## Surveillance du réarmement par Mu

Le [test de panne](TESTS.md#timer-watch) conserve le profil m1n1 [t6040-timer](#hv-timer-build) et le FD de laboratoire. Relancer `sh scripts/build-emulator.sh --timer` pour activer la nouvelle fonction `uc_ob_loss` dans le moteur local. Le script reconnaît le profil précédent et vérifie les sources d’origine. La commande `sh scripts/mu_probe.sh "$mu" --timer-watch` permet de compiler séparément la sonde que le test reconstruit automatiquement. Le mode ordinaire `--timer-load` conserve sa boucle de calcul sans surveillance.

Les [essais simultanés](TESTS.md#timer-multi) réutilisent cette construction. Dans `scripts/test-lab.sh`, renseigner `OB_MU_TIMER_MULTI` avec le répertoire m1n1 du profil minuteur et garder les paramètres Mu et UART habituels. Le banc exécute successivement les modes `stall`, `late` et `withhold`. La liste `OB_WATCH_CPUS` vaut `2,5,11` par défaut. Sa dernière cible reçoit le signal retardé ou retenu. `OB_MULTI_SECONDS` vaut 15 s par essai et doit être compris entre 12 et 600 pour cette série.

## Surveillance du CPU 0 et gel complet

Les [essais de gel](TESTS.md#watch-primary) utilisent le même profil minuteur et le même FD UART. Chaque test recompile la sonde `--timer-watch` avec son journal étendu et le gestionnaire secondaire. Ne pas réutiliser une ancienne sonde précompilée. Pour activer le contrôle de la limite de temps hôte et les sept essais Mu dans `scripts/test-lab.sh`, renseigner `OB_MU_WATCH_STALL` avec le dossier de référence m1n1 du profil t6040-timer et garder les paramètres Mu et UART habituels. Le banc espace les tranches secondaires de 250 ms par défaut.

<a name="build-failover"></a>

## Relève du shell et désactivation de CNTP

Reprendre les prérequis du [profil minuteur](#hv-timer-build), le même FD UART et le même arbre Mu. La construction suivante applique en plus [la désactivation de CNTP](port/timer_park.patch). Elle est réservée à l’émulation sans VHE.

~~~sh
. scripts/env.sh
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 \
    OB_RV_MIXED=1 OB_AIC_RELAY=1 OB_HV_IRQ=1 OB_HV_TIMER=1 OB_TIMER_PARK=1 \
    sh scripts/reference.sh t6040-halt
~~~

Conserver le chemin de la première ligne dans la variable `park`. Vérifier les deux images avec le [manifeste](audit/t6040-park.sha256). Le profil historique conserve ses empreintes et ses adresses.

~~~sh
manifest="$PWD/audit/t6040-park.sha256"
(cd "$park/m1n1_windows/build" && shasum -a 256 -c "$manifest")
sh scripts/mu_probe.sh "$mu" --failover
~~~

Le [banc de relève](TESTS.md#shell-failover) recompile la sonde EFI à chaque essai. Utiliser `OB_MU_FAILOVER="$park"` avec les paramètres Mu et UART de `scripts/test-lab.sh` pour activer les cinq essais. Le script limite `OB_TIMER_PARK=1` à ces essais.

<a name="build-command"></a>

## Commande UEFI avec reprise du calcul

Réutiliser le [profil avec arrêt de CNTP](#build-failover), le même FD UART et la même arborescence Mu. La nouvelle commande est une application de laboratoire. Elle utilise `EFI_SHELL_PARAMETERS_PROTOCOL` pour lire les arguments transmis par le shell.

~~~sh
. scripts/env.sh
sh scripts/mu_probe.sh "$mu" --command
~~~

Le [banc de reprise](TESTS.md#command-recovery) fabrique son disque en mémoire avec cette variante d’OBPROBE.EFI. La commande `fs2:\EFI\BOOT\OBPROBE.EFI sum 256` est saisie par le banc après la première invite. L’argument de `sum` est un nombre de lots de 65 536 entiers, compris entre 1 et 1 024. La campagne utilise 256 lots. Ne pas substituer l’image de la sonde `--failover`.

La sonde `--command` utilise désormais `CASAL` et nécessite le profil ARM64 avec LSE. Son verrou privé se trouve dans la page réservée du CPU 4. Pour activer les quinze scénarios dans `scripts/test-lab.sh`, définir `OB_MU_COMMAND="$park"` avec le dossier m1n1 vérifié, en conservant les paramètres habituels de Mu et de l’UART.

<a name="dist-build"></a>

## Distributeur Mu et page partagée à douze cœurs

Reprendre le [profil minuteur](#hv-timer-build), son émulateur, son arbre Mu et le FD UART de laboratoire. Construire dans un nouveau répertoire et affecter à `dist` le chemin affiché en première ligne.

~~~sh
. scripts/env.sh
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 \
    OB_RV_MIXED=1 OB_AIC_RELAY=1 OB_HV_IRQ=1 OB_HV_TIMER=1 OB_TIMER_PARK=1 \
    OB_HV_DIST=1 sh scripts/reference.sh t6040-halt
~~~

Avec `mu` pour l’arbre assemblé, `uart` pour le FD et `acpi` pour le répertoire des tables T6040, lancer les quatre [nouveaux essais](TESTS.md#memory-vgic).

~~~sh
manifest="$PWD/audit/t6040-dist.sha256"
(cd "$dist/m1n1_windows/build" && shasum -a 256 -c "$manifest")
OB_UC_EL2=timer python3 -B tests/test_window_smp.py "$dist"
OB_UC_EL2=timer OB_TIMER_PARK=1 python3 -B tests/test_hv_dist.py "$dist" "$mu" "$uart" "$acpi"
~~~

Pour les ajouter à la suite de laboratoire, fournir `OB_MU_DIST="$dist"` avec les paramètres habituels `OB_MU_FD` et `OB_MU_UART`. Les décalages de symboles des deux tests sont liés au manifeste. Une autre image exige une nouvelle vérification des sites dans l’ELF brut.

<a name="sync42-build"></a>

## Rendez-vous m1n1 et plan 42 bits

Reprendre les prérequis du [distributeur](#dist-build). Utiliser un répertoire neuf et conserver dans `sync42` la première ligne de la construction.

~~~sh
. scripts/env.sh
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 \
    OB_RV_MIXED=1 OB_AIC_RELAY=1 OB_HV_IRQ=1 OB_HV_TIMER=1 OB_TIMER_PARK=1 \
    OB_HV_DIST=1 OB_HV_SYNC42=1 sh scripts/reference.sh t6040-halt
~~~

Avec `mu` pour l’arbre assemblé, `uart` pour le FD UART 36 bits épinglé et `acpi` pour les tables T6040, exécuter les contrôles suivants.

~~~sh
manifest="$PWD/audit/t6040-sync42.sha256"
(cd "$sync42/m1n1_windows/build" && shasum -a 256 -c "$manifest")
python3 -B tests/test_gic42.py "$mu" "$acpi"
OB_UC_EL2=timer python3 -B tests/test_window_auto.py "$sync42"
OB_UC_EL2=timer OB_TIMER_PARK=1 python3 -B tests/test_hv_high.py "$sync42" "$mu" "$uart" "$acpi"
~~~

La suite de laboratoire accepte aussi `OB_MU_SYNC42="$sync42"` avec les paramètres Mu et UART habituels. Le [repli en mémoire](audit/sync42.md) reste réservé au FD UART épinglé. Aucun FD adapté n’est exporté.

Pour produire les sources seules, utiliser `python3 -B scripts/mu_profile.py "$mu" --uart --gic42`. Pour reconstruire le FD dans la VM de référence disponible, la commande prévue est `bash scripts/mu-rebuild.sh --uart --gic42 "$mu" "$ref"`, avec `ref` pour le dossier de référence Linux. Le [profil natif validé en émulation](#winpe-build) exige son empreinte et son propre site de lecture PrePi.

<a name="ipi-build"></a>

## Sortie par IPI et interface CPU GICv3

Reprendre les prérequis [du profil 42 bits](#sync42-build) et les mêmes variables `mu`, `uart` et `acpi`. Construire un moteur séparé et une nouvelle copie de m1n1. La première ligne de la construction de m1n1 indique le chemin à conserver dans `ipi`.

~~~sh
. scripts/env.sh
sh scripts/build-emulator.sh --ipi
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 \
    OB_RV_MIXED=1 OB_AIC_RELAY=1 OB_HV_IRQ=1 OB_HV_TIMER=1 OB_TIMER_PARK=1 \
    OB_HV_DIST=1 OB_HV_SYNC42=1 OB_HV_IPI=1 sh scripts/reference.sh t6040-halt
~~~

Vérifier le manifeste avant les [essais IPI et ICC](TESTS.md#ipi-icc). Les adresses de contrôle du banc sont propres à cette construction.

~~~sh
manifest="$PWD/audit/t6040-ipi.sha256"
(cd "$ipi/m1n1_windows/build" && shasum -a 256 -c "$manifest")
OB_UC_EL2=timer OB_UC_IPI=1 python3 -B tests/test_window_ipi.py "$ipi"
OB_UC_EL2=timer OB_UC_IPI=1 OB_TIMER_PARK=1 \
    python3 -B tests/test_hv_icc.py "$ipi" "$mu" "$uart" "$acpi"
~~~

Pour la suite de laboratoire, ajouter `OB_MU_IPI="$ipi"` aux paramètres Mu, FD témoin et UART. La fenêtre mémoire réservée au premier essai reste désarmée pendant le démarrage de Mu. L’émulateur ne communique avec aucun contrôleur physique.

<a name="sgi-build"></a>

## Pilote GICv3 de Mu et interruptions logicielles

Garder les variables `mu`, `uart` et `acpi` du [profil IPI](#ipi-build). Construire le moteur isolé, puis conserver dans `sgi` le répertoire indiqué sur la première ligne de la construction de m1n1.

~~~sh
. scripts/env.sh
sh scripts/build-emulator.sh --sgi
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 \
    OB_RV_MIXED=1 OB_AIC_RELAY=1 OB_HV_IRQ=1 OB_HV_TIMER=1 OB_TIMER_PARK=1 \
    OB_HV_DIST=1 OB_HV_SYNC42=1 OB_HV_IPI=1 OB_HV_SGI=1 sh scripts/reference.sh t6040-halt
~~~

Contrôler les deux empreintes et lancer les [cinq démarrages](TESTS.md#gicv3-sgi) avec le FD UART épinglé.

~~~sh
manifest="$PWD/audit/t6040-sgi.sha256"
(cd "$sgi/m1n1_windows/build" && shasum -a 256 -c "$manifest") || exit 1
for test in tests/test_hv_gicv3.py tests/test_hv_sgi.py; do
    OB_UC_EL2=timer OB_UC_IPI=sgi OB_TIMER_PARK=1 python3 -B "$test" \
        "$sgi" "$mu" "$uart" "$acpi" || exit 1
done
~~~

La suite de laboratoire accepte aussi `OB_MU_SGI="$sgi"` avec ses paramètres Mu habituels. Le [profil](audit/gicv3-sgi.md) réserve les écritures des redistributeurs à l’expérience en émulation.

<a name="multi-build"></a>

## Charge PSCI, SGI et minuteurs à douze cœurs

Depuis la racine sur macOS ARM64, garder les variables `mu`, `uart` et `acpi` du [profil IPI](#ipi-build). Le moteur `uc-multi` utilise le même paquet Unicorn 2.1.4 et un répertoire de compilation distinct. La première ligne de la construction m1n1 donne le répertoire à affecter à `multi`.

```sh
. scripts/env.sh
sh scripts/build-emulator.sh --multi
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 \
    OB_RV_MIXED=1 OB_AIC_RELAY=1 OB_HV_IRQ=1 OB_HV_TIMER=1 OB_TIMER_PARK=1 \
    OB_HV_DIST=1 OB_HV_SYNC42=1 OB_HV_IPI=1 OB_HV_SGI=1 OB_HV_SMP_GIC=1 \
    sh scripts/reference.sh t6040-halt
```

Après avoir défini `multi`, vérifier les deux empreintes et lancer les essais en série.

```sh
manifest="$PWD/audit/t6040-multi.sha256"
(cd "$multi/m1n1_windows/build" && shasum -a 256 -c "$manifest") || exit 1
for seconds in 12 60; do
    OB_UC_EL2=timer OB_UC_IPI=multi OB_TIMER_PARK=1 OB_LOAD_REST_MS=250 \
        python3 -B tests/test_psci_gic.py "$seconds" "$multi" "$mu" "$uart" "$acpi" || exit 1
done
```

Avec les paramètres habituels de `scripts/test-lab.sh`, définir `OB_MU_MULTI="$multi"` pour inclure cet essai. La durée `OB_MULTI_SECONDS` vaut 12 secondes par défaut. Choisir un multiple de quatre entre 8 et 600 pour enchaîner des cycles complets. [Contrôles](TESTS.md#psci-gic) · [Hypothèses du banc](audit/psci-gic.md).

<a name="mu-xhci"></a>

## Tester la première commande xHCI dans Mu

Utiliser le moteur `--sgi`, les variables `mu` et `acpi` du banc GICv3 et le [FD 42 bits natif](#winpe-build) dans `fd42`. Aucun média Windows requis. Compiler dans un dossier de travail distinct.

~~~sh
. scripts/env.sh
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 \
    OB_RV_MIXED=1 OB_AIC_RELAY=1 OB_HV_IRQ=1 OB_HV_TIMER=1 OB_TIMER_PARK=1 \
    OB_HV_DIST=1 OB_HV_SYNC42=1 OB_HV_IPI=1 OB_HV_SGI=1 OB_HV_XHCI=1 \
    sh scripts/reference.sh t6040-halt
~~~

Définir `xhci` avec le dossier affiché sur la première ligne. Vérifier les empreintes, puis les trois démarrages du [profil USB](audit/mu-xhci.md).

~~~sh
(
    set -e
    manifest="$PWD/audit/t6040-xhci.sha256"
    (cd "$xhci/m1n1_windows/build" && shasum -a 256 -c "$manifest")
    OB_UC_EL2=timer OB_UC_IPI=sgi OB_TIMER_PARK=1 python3 -B tests/test_hv_xhci.py \
        "$xhci" "$mu" "$fd42" "$acpi"
)
~~~

Pour le modèle seul, lancer `python3 -B tests/test_mu_xhci.py -v`. Réserver cette sonde au banc émulé. Elle suppose les registres et la RAM de ce profil.

<a name="mu-hid"></a>

## Tester le clavier USB émulé

Depuis le dépôt sur le SSD, préparer le [profil xHCI de Mu](#mu-xhci) et le [FD 42 bits](#winpe-build). Le premier essai utilise le binaire xHCI déjà épinglé, le moteur SGI et une application UEFI. Il vérifie la détection du port, les descripteurs, un appui sur V et son relâchement. Aucun média Microsoft requis.

~~~sh
. scripts/env.sh
python3 -B tests/test_mu_keyboard.py -v
OB_UC_EL2=timer OB_UC_IPI=sgi OB_TIMER_PARK=1 python3 -B tests/test_hv_hid.py \
    "$xhci" "$mu" "$fd42" "$acpi"
~~~

Pour le second essai, préparer le moteur et le média du [banc NT](#winpe-nt-build), puis compiler le profil combiné dans son propre dossier. Affecter à `ntusb` le chemin affiché sur la première ligne.

~~~sh
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 \
    OB_RV_MIXED=1 OB_AIC_RELAY=1 OB_HV_IRQ=1 OB_HV_TIMER=1 OB_TIMER_PARK=1 \
    OB_HV_DIST=1 OB_HV_SYNC42=1 OB_HV_IPI=1 OB_HV_SGI=1 OB_HV_XHCI=1 \
    OB_HV_SMP_GIC=1 OB_HV_WINPE=1 sh scripts/reference.sh t6040-halt
~~~

~~~sh
(
    set -e
    manifest="$PWD/audit/t6040-winpe-usb.sha256"
    (cd "$ntusb/m1n1_windows/build" && shasum -a 256 -c "$manifest")
    export OB_UC_EL2=timer OB_TIMER_PARK=1 OB_UC_IPI=multi OB_UC_WINPE=1
    python3 -B tests/test_winpe_init.py --usb "$media" "$ntusb" "$mu" "$fd42" "$acpi"
)
~~~

`--usb` conserve le WIM original et la DSDT native. L’essai utilise le primaire émulé et le clavier virtuel, sans clavier hôte. Le clavier est présent dès le démarrage du contrôleur. Le test attend deux observations de l’invite avant toute frappe. Le succès exige les trois commandes, leurs réponses et le retour de l’invite. Un simple chargement du pilote ne suffit pas. Le marqueur `STOP` et la limite résidente de 4 Gio restent actifs. Le banc laisse 1 500 s au noyau et au scénario de frappe. [Détails et limites](audit/mu-hid.md).

### Session interactive avec le clavier de Mu

Reprendre le profil combiné et ses variables ci-dessus. Lancer depuis le terminal du SSD.

~~~sh
(
    export OB_UC_EL2=timer OB_TIMER_PARK=1 OB_UC_IPI=multi OB_UC_WINPE=1
    python3 -B -u tests/test_winpe_init.py --usb-interactive "$media" "$ntusb" "$mu" "$fd42" "$acpi"
)
~~~

Après la première invite stable dans Windows PE, attendre `USB [1/6]` côté hôte. Entrer une commande par ligne. Le banc reconnaît `ver`, `cd`, `dir /b cmd.exe` et `echo test 6040`. La commande locale `:corriger` saisit volontairement `vev`, vérifie les pixels, émet Retour arrière puis `r` et contrôle la réponse de `ver`. Une entrée non reconnue ne déclenche aucune touche. Terminer avec `:quit` ou fermer le flux entre deux commandes. Au moins une réponse est exigée pour un succès. La limite de six commandes préserve tout l’historique à l’écran, même pour six `ver`.

Le mode `--interactive` sans USB reste celui de la sonde de console sur une copie de travail. Ne pas combiner les deux options. Les modes USB gardent le WIM original et les délais du [banc clavier](#mu-hid).

<a name="winpe-nt-build"></a>

## Démarrer le noyau en émulation

Pour vérifier seulement le détecteur et la gestion de l’arrêt avec Python 3, exécuter `python3 -B tests/test_winpe_console.py -v` depuis la racine. Aucun média n’est requis.

Pour analyser une capture déjà enregistrée, passer le chemin du fichier `gop.bmp` à `python3 -B tests/winpe_console.py`. Le lecteur attend le BMP 32 bits de 2 560 × 1 600 généré par `save_frame`. Il renvoie 0 si l’image montre une invite vide, 1 si elle reste incertaine et 2 si le fichier est invalide. Une image isolée ne mesure ni les trois secondes de stabilité ni la réponse à une commande.

Chaque lancement de `test_winpe_init.py` affiche le chemin d’un fichier `STOP` dans un dossier de travail unique. Pour interrompre le test, utiliser Ctrl+C ou créer ce fichier vide depuis la racine du dépôt avec `touch` suivi du chemin exact affiché. Le surveillant vérifie la demande toutes les 200 ms et appelle `emu_stop` sur ce seul moteur. Attendre la fin du processus avant l’éjection du disque. Le code 130 signale une interruption. Quand le diagnostic `--continue` a atteint le noyau, le bloc de sortie tente aussi d’écrire `gop.bmp` dans ce dossier. Une coupure brutale ou la limite mémoire peuvent empêcher cette écriture.

Préparer d’abord le [média et le FD natif](#winpe-build). Le profil suivant possède son propre binaire m1n1 et son propre moteur. Reconstruire le moteur avec `sh scripts/build-emulator.sh --winpe` après les modifications de CNTV et de WFI, même si une version précédente existe dans le cache. Vérifier en particulier le test `test_idle_half_second` avant la saisie interactive. La première ligne de la compilation m1n1 indique le dossier à affecter à `nt`. Aucun périphérique physique n’est utilisé.

~~~sh
sh scripts/build-emulator.sh --winpe
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 OB_RV_MIXED=1 OB_AIC_RELAY=1 \
    OB_HV_IRQ=1 OB_HV_TIMER=1 OB_TIMER_PARK=1 OB_HV_DIST=1 OB_HV_SYNC42=1 \
    OB_HV_IPI=1 OB_HV_SGI=1 OB_HV_SMP_GIC=1 OB_HV_WINPE=1 sh scripts/reference.sh t6040-halt
~~~

~~~sh
(
    set -e
    manifest="$PWD/audit/t6040-winpe.sha256"
    (cd "$nt/m1n1_windows/build" && shasum -a 256 -c "$manifest")
    export OB_UC_EL2=timer OB_TIMER_PARK=1 OB_UC_IPI=multi OB_UC_WINPE=1
    python3 -B tests/test_winpe_vectors.py "$nt" -v
    python3 -B tests/test_winpe_secondary.py "$nt" "$fd42"
    python3 -B tests/test_winpe_irq.py "$media" "$nt" "$mu" "$fd42" "$acpi"
    python3 -B tests/test_winpe_init.py "$media" "$nt" "$mu" "$fd42" "$acpi"
)
~~~

La sonde `test_winpe_secondary.py` peut aussi être lancée seule sans média Windows. Elle utilise le profil NT de m1n1, le FD 42 bits et un programme synthétique en RAM. Avec le média d’origine, lancer dans le même environnement la commande suivante pour observer le premier démarrage secondaire de Windows.

~~~sh
OB_UC_EL2=timer OB_TIMER_PARK=1 OB_UC_IPI=multi OB_UC_WINPE=1 \
    python3 -B -u tests/test_winpe_init.py --dual-entry "$media" "$nt" "$mu" "$fd42" "$acpi"
~~~

Cette sonde s’arrête au retour de l’appel PSCI sur le primaire. XHC1 est désactivé dans la DSDT en mémoire. Utiliser séparément le profil USB pour tester le clavier. L’option `--all-cpus` reste un témoin à un seul moteur.

<a name="winpe-pair"></a>

### Maintenir deux processeurs dans Windows PE

Recompiler le moteur avec `sh scripts/build-emulator.sh --winpe` pour activer le découpage en tranches. Utiliser la configuration du [profil USB](#mu-hid), avec le média d’origine. Pour le profil multicœur, recompiler séparément m1n1 en ajoutant `OB_HV_WINPE_PAIR=1`. Affecter à `ntpair` le dossier affiché sur la première ligne. Garder `ntusb` pour le témoin monocœur.

~~~sh
OB_RENDEZVOUS=1 OB_RV_QUARANTINE=1 OB_PSCI_PARALLEL=1 OB_PSCI_INFLIGHT=1 \
    OB_RV_MIXED=1 OB_AIC_RELAY=1 OB_HV_IRQ=1 OB_HV_TIMER=1 OB_TIMER_PARK=1 \
    OB_HV_DIST=1 OB_HV_SYNC42=1 OB_HV_IPI=1 OB_HV_SGI=1 OB_HV_XHCI=1 \
    OB_HV_SMP_GIC=1 OB_HV_WINPE=1 OB_HV_WINPE_PAIR=1 sh scripts/reference.sh t6040-halt
~~~

Les commandes suivantes lancent les contrôles sans Windows, puis le scénario automatique à deux CPU.

~~~sh
(
    set -e
    ulimit -c 0
    export OB_UC_EL2=timer OB_TIMER_PARK=1 OB_UC_IPI=multi OB_UC_WINPE=1
    python3 -B tests/test_winpe_vectors.py "$nt" -v
    python3 -B tests/test_winpe_secondary.py "$nt" "$fd42"
    manifest="$PWD/audit/t6040-winpe-pair.sha256"
    (cd "$ntpair/m1n1_windows/build" && shasum -a 256 -c "$manifest")
    export OB_UC_WINPE_USB=1
    python3 -B tests/test_winpe_secondary.py "$ntpair" "$fd42"
    python3 -B -u tests/test_winpe_init.py --dual --usb "$media" "$ntpair" "$mu" "$fd42" "$acpi"
)
~~~

#### Saisie guidée à deux CPU

Remplacer `--usb` par `--usb-interactive` dans le scénario ci-dessus. Attendre la question `USB [1/6]`. Entrer `:corriger` et attendre la réponse à `ver`. Laisser passer au moins une minute à la deuxième invite, puis entrer `cd`, `dir /b cmd.exe`, `echo test 6040`, `ver` et `:corriger`, à raison d’une commande par ligne. Le banc quitte après la sixième réponse. La commande locale `:quit` permet un arrêt anticipé après au moins une réponse.

Pour chaque ligne, le journal indique le temps d’attente avant sa sélection, puis la durée jusqu’au contrôle de la réponse, les hausses des deux compteurs de PPI 18, le nombre de SPI 857 acquittés et les rapports HID livrés. Une réponse exige une hausse sur chaque CPU pendant la commande. L’activité pendant la pause ne compte pas pour ce contrôle.

Pour isoler le démarrage sans XHC1, retirer `OB_UC_WINPE_USB` de l’environnement, utiliser `"$nt"` et choisir `--dual --phase1` ou `--dual --continue`. Le premier mode vise `IoInitSystem` en 165 s, les modes prolongés visent la console en 2 400 s après l’entrée NT. Le plafond de mémoire résidente reste de 4 Gio. La présence d’un fichier STOP ou un arrêt du noyau invalide l’essai.

<a name="winpe-quad-build"></a>

### Windows PE à quatre CPU

Utiliser le profil `nt` de base sans XHC1, le FD 42 bits et le WIM d’origine. La modification de la MADT est limitée à la mémoire de la VM. Les deux sondes sans média contrôlent deux, quatre et huit moteurs avant l’essai sur le noyau.

~~~sh
(
    set -e
    ulimit -c 0
    unset OB_UC_WINPE_USB
    export OB_UC_EL2=timer OB_TIMER_PARK=1 OB_UC_IPI=multi OB_UC_WINPE=1
    python3 -B tests/test_winpe_vectors.py "$nt" -v
    python3 -B tests/test_winpe_secondary.py "$nt" "$fd42"
    python3 -B -u tests/test_winpe_init.py --quad --phase1 "$media" "$nt" "$mu" "$fd42" "$acpi"
)
~~~

Le test court `--quad --phase1` s’arrête à l’entrée dans `IoInitSystem`, après trois appels PSCI. Le délai de 165 s court depuis l’entrée NT. Pour poursuivre sans XHC1, remplacer `--phase1` par `--continue`. Le banc attend deux lectures de l’invite vide.

<a name="winpe-octa-build"></a>

#### Phase 1 à huit CPU en émulation

Reprendre le profil `nt` du [test à quatre CPU](#winpe-quad-build), sans XHC1. Après les deux tests hors média, lancer une seule VM à la fois.

~~~sh
(
    set -e
    ulimit -c 0
    unset OB_UC_WINPE_USB
    export OB_UC_EL2=timer OB_TIMER_PARK=1 OB_UC_IPI=multi OB_UC_WINPE=1
    python3 -B -u tests/test_winpe_init.py --octa --phase1 "$media" "$nt" "$mu" "$fd42" "$acpi"
)
~~~

`--phase1` exige l’admission des sept secondaires, la progression des huit moteurs, le retour de `KeStartAllProcessors` et l’entrée dans `IoInitSystem` sous 720 s après l’entrée NT. Remplacer `--phase1` par `--drivers` pour viser dix retours nuls de pilotes intégrés en 960 s. Ces délais sont des bornes d’essai. La limite résidente reste de 4 Gio. Le profil refuse la console prolongée, le clavier et le témoin à douze CPU déclarés.

#### Pilotes et clavier USB à quatre CPU

Reprendre la [compilation multicœur avec XHC1](#winpe-pair) dans `ntpair`. Conserver le média ARM64 d’origine. Ce scénario vérifie le stockage et le passage en mode utilisateur avant la saisie.

~~~sh
(
    set -e
    ulimit -c 0
    export OB_UC_EL2=timer OB_TIMER_PARK=1 OB_UC_IPI=multi OB_UC_WINPE=1 OB_UC_WINPE_USB=1
    manifest="$PWD/audit/t6040-winpe-pair.sha256"
    (cd "$ntpair/m1n1_windows/build" && shasum -a 256 -c "$manifest")
    python3 -B tests/test_winpe_secondary.py "$ntpair" "$fd42"
    python3 -B -u tests/test_winpe_init.py --quad --usb "$media" "$ntpair" "$mu" "$fd42" "$acpi"
)
~~~

`--usb` sélectionne successivement `ver`, `cd` et `echo test 6040`. L’option `--usb-interactive` utilise le même menu que sur deux CPU. Chaque commande exige une réponse à l’écran et une progression des quatre minuteurs. Les profils prolongés à quatre CPU autorisent 4 200 s après l’entrée NT et conservent la limite de 4 Gio résidents. Le fichier STOP indiqué au lancement interrompt l’essai.

Pour prolonger la saisie à quatre CPU, remplacer `--usb` par `--usb-interactive`. Attendre le premier menu. Envoyer `:corriger`, attendre la réponse, laisser la console au repos au moins deux minutes puis choisir `cd` et `dir /b cmd.exe`. Après la troisième réponse, attendre au moins 40 s, puis envoyer `echo test 6040`, `ver` et `:corriger`, une ligne par choix. La sixième réponse clôt l’essai. `:corriger` saisit volontairement `vev`, vérifie l’écho, puis transmet Retour arrière et `r` avant Entrée.

Pour contrôler uniquement le chargement de `sacdrv`, reprendre le [profil de phase 1](#winpe-quad-build) sans XHC1 avec `--quad --drivers` à la place de `--quad --phase1`. Le profil à deux moteurs accepte aussi `--dual --drivers`. Délai de 360 s après l’entrée NT. Relever le nom du service, le statut, la présence de SPCR dans la XSDT active et les dix retours nuls. L’arrêt précède la vérification du stockage.

Dès l’entrée dans `IoInitSystem`, le test prolongé relève le bit IPI et les acquittements du CPU 2 à la fin de chaque tour. Il exige au moins une attente suivie d’un acquittement et rejette une attente observée pendant 45 s. Consulter le [détail du suivi](audit/winpe-nt.md) pour interpréter les mesures.

### Profils de référence

En monocœur, pour `--usb` et `--usb-interactive`, remplacer le profil `"$nt"` par [le profil combiné `"$ntusb"`](#mu-hid). Le test court s’arrête au retour de `MiZeroPhysicalPage`. Placer une option avant `"$media"` pour choisir un autre arrêt.

| Option | Critère | Délai après l’entrée NT |
|---|---|---|
| Aucune | Première page remise à zéro après initialisation de l’horloge | 45 s |
| `--quad --continue` | Pilotes, premier appel depuis EL0 et invite stable sans XHC1 | 4 200 s |
| `--quad --usb` ou `--quad --usb-interactive` | [Quatre CPU avec XHC1](#winpe-quad-build), réponses à l’écran et suivi des IPI | 4 200 s |
| `--quad --phase1` | Trois appels PSCI réussis, quatre minuteurs actifs et entrée dans `IoInitSystem` | 165 s |
| `--dual --phase1` | Retour de `KeStartAllProcessors` après un `CPU_ON` et suivi des deux minuteurs | 165 s |
| `--dual --continue` | Invite stable avec deux CPU, sans XHC1 | 2 400 s |
| `--dual --usb` ou `--dual --usb-interactive` | [Profil à deux CPU avec XHC1](#winpe-pair), commandes automatiques ou guidées | 2 400 s |
| `--dual-entry` | Deux moteurs, entrée en EL1 du CPU 1 puis retour de `CPU_ON` au CPU 0 | 90 s |
| `--phase1` | Retour de `KeStartAllProcessors` sans PSCI `CPU_ON`, puis entrée dans `IoInitSystem` | 90 s |
| `--drivers` | Dix codes nuls de `IopInitializeBuiltinDriver` | 130 s |
| `--storage` | Codes nuls pour `partmgr`, `volume`, `Ramdisk`, `disk` et retour nul de `IopInitializeBootDrivers` | 160 s |
| `--user` | Contrôles de stockage, retours nuls des pilotes système et de `IoInitSystem`, puis appel SVC depuis EL0 après la tentative d’insertion de `smss.exe` | 220 s |
| `--continue` | Vérifications de stockage et du passage en EL0 puis deux observations de l’invite vide après `wpeinit`. | 1 300 s |
| `--usb-interactive` | Même profil USB, une à six commandes choisies au terminal. | 1 500 s |
| `--usb` | [WIM original avec XHC1](#mu-hid), trois commandes au clavier USB émulé, réponses et retour à l’invite. | 1 500 s |
| `--keys` | Copie temporaire, retour nul de `wpeinit`, écho de `ver`, version 10.0.26100 et nouvelle invite. | 1 500 s |
| `--interactive` | Une à seize lignes dans la même console, vérification de chaque réponse. | 1 500 s |

Pour tester la saisie après le témoin `--continue`, reprendre les mêmes variables et la même configuration d’environnement. Le test exige Apple Clang, le `rust-lld` du cache local et `wimlib-imagex` sur le chemin de recherche. Il refuse `--all-cpus`. La copie de travail est créée dans `build/` puis supprimée après lecture. La sonde s’exécute dans la VM, jamais sur macOS.

~~~sh
python3 -B tests/test_winpe_init.py --keys "$media" "$nt" "$mu" "$fd42" "$acpi"
~~~

L’arrêt par fichier `STOP` et la sauvegarde de `gop.bmp` sont identiques à ceux de `--continue`. Le [détail des codes de sortie de la sonde](audit/winpe-nt.md) aide à distinguer un problème de démarrage, de frappe et de réponse.

### Clavier USB virtuel sous QEMU

Ce test indépendant du banc Mu emploie la machine `virt`, EDK2 et le média ARM64 en-US d’origine. Depuis la racine du dépôt sur le SSD, utiliser le dossier Media déjà préparé. Le profil de compilation séparé requiert Pixman et GLib déjà disponibles dans `/opt/homebrew` et les [archives locales vérifiées](audit/qemu-deps.sha256).

~~~sh
. scripts/env.sh
sh scripts/build-qemu.sh --hid
python3 -B scripts/winpe_hid.py "$media"
~~~

Pour choisir l’ordre des commandes, relancer avec `python3 -B scripts/winpe_hid.py --interactive "$media"`. Attendre l’invite du terminal. Entrer au plus six lignes parmi `ver`, `cd` et `echo test 6040`. La ligne `:quit` ferme le banc. Une saisie non reconnue arrête le test avant transmission. Délai de saisie de 90 secondes par ligne, limite globale de 480 secondes pour la VM.

Le dernier écran reste dans `screen.ppm` dans le dossier `build/winpe-hid.*` affiché au lancement. Les tests sans média se lancent avec `python3 -B tests/test_winpe_hid.py -v`. [Méthode et limites](audit/winpe-hid.md).

### Saisir plusieurs commandes WinPE

Depuis le terminal du banc, une fois les variables et l’environnement du test NT préparés, lancer une seule instance.

~~~sh
python3 -B tests/test_winpe_init.py --interactive "$media" "$nt" "$mu" "$fd42" "$acpi"
~~~

Attendre le message `WinPE [1/16] >`. Saisir une commande puis Entrée. Le terminal affiche la réponse de Windows avant de proposer la ligne suivante. Le premier démarrage peut demander une vingtaine de minutes.

| Saisie | Contrôle |
|---|---|
| `ver` | Version du WIM épinglé |
| `cd` | Répertoire courant sur X: |
| `dir /b cmd.exe` | Présence de l’exécutable dans le répertoire courant |
| `dir /b win*.exe` | Trois exécutables commençant par win |
| `dir /b wp*.exe` | Trois exécutables commençant par wp |
| `dir /b w*.exe` | Treize exécutables commençant par w |
| `echo bonjour 29` | Restitution du texte choisi |
| `:quit` | Fin de session gérée par le banc, sans envoi à Windows |

Pour `echo`, saisir de 1 à 32 caractères parmi les lettres minuscules ASCII, les chiffres et les espaces internes. Les textes `on` et `off` sont réservés. La saisie se fait ligne par ligne avec les touches d’édition du terminal avant validation. Les messages peuvent apparaître dans les journaux locaux et la capture GOP. N’utiliser que des données de test.

La session se termine après seize commandes, sur `:quit` ou en fin de flux. Une session vide, une réponse incorrecte ou la perte de l’invite ne valident pas le test. La sonde attend au maximum 480 fois 250 ms invitées par ligne, dans la limite globale du banc. Le fichier `STOP` et Ctrl+C restent disponibles pendant l’attente.

### Rejouer le défilement de la console

Le [scénario de seize commandes](tests/winpe_scroll.txt) intercale six listes de fichiers et des réponses courtes. Le terminal lit la ligne suivante après validation du résultat précédent. Exécuter ce test séparément de la saisie manuelle.

~~~sh
python3 -B tests/test_winpe_init.py --interactive "$media" "$nt" "$mu" "$fd42" "$acpi" < tests/winpe_scroll.txt
~~~

Vérifier le code 0, les 16 commandes, les 48 lignes de réponse non vides et un déplacement positif de la fenêtre. Pour relire la capture finale, passer le chemin de `gop.bmp` affiché par le banc à `python3 -B tests/winpe_console.py --scrolled`. Garder le mode sans option pour le témoin de démarrage.

Le test séparé `test_winpe_irq.py` observe la PPI de Mu avant l’entrée du noyau. Le profil monocœur active uniquement le premier GICC et déclare XHC1 absent dans les tables ACPI en RAM, sauf avec le profil USB dédié. Avec `--all-cpus --continue`, les tables restent intactes pour reproduire le refus PSCI avec douze CPU annoncés et un seul moteur. Aucun de ces profils ne pilote de périphérique physique. Le diagnostic prolongé enregistre la surface vidéo de la VM dans un nouveau dossier `build/mu-winpe.*/gop.bmp`. Cet affichage reste sur le SSD externe. Le contrôle visuel est propre au WIM, à la police, à la position de la fenêtre et à la résolution de 2 560 × 1 600. Un rendu différent demande une nouvelle vérification manuelle. L’arrêt sur invite visible ne teste aucune saisie. Une expiration reste un échec du test.

Une alarme couvre le lancement complet (165 s pour le test de la PPI, 475 s pour `--user`, 1 515 s pour `--continue`, 1 715 s pour `--keys` ou `--interactive`, 360 s pour les autres essais du noyau). Le banc surveille le pic de mémoire résidente du processus chaque seconde et arrête le test au-delà de 4 Gio (code 91). [Résultats et limites](audit/winpe-nt.md).

<a name="winpe-build"></a>

## Mu 42 bits et disque Windows PE ARM64

Reprendre [le moteur et le profil multi](#multi-build), les variables `mu`, `acpi` et `multi`, puis la VM Ubuntu ARM64 de référence (`ref`). La construction se fait dans une copie de travail. [L’essai du 24 décembre](audit/winpe.md) a exécuté le même script invité sous QEMU TCG, Lima étant indisponible.

~~~sh
. scripts/env.sh
bash scripts/mu-rebuild.sh --uart --gic42 "$mu" "$ref"
~~~

Définir `fd42` avec le chemin du nouveau `J614s-lab.fd`. Utiliser uniquement le fichier dont l’empreinte correspond. Un résultat différent exige une nouvelle analyse du volume et de PrePi.

Préparer séparément un [média Microsoft WinPE ARM64](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/download-winpe--windows-pe) sur une machine disposant de l’ADK et du complément WinPE. Par exemple, exécuter `copype arm64 C:\WinPE_arm64` dans son environnement de déploiement. Copier le contenu de `media` sur le SSD dans un dossier ignoré sous `cache` et définir `media` avec son chemin. Aucune ISO, clé USB ni écriture de partition requise. Le [jeu de référence](audit/winpe.md) est en anglais américain.

~~~sh
manifest="$PWD/audit/mu42.sha256"
(cd "$(dirname "$fd42")" && shasum -a 256 -c "$manifest") || exit 1
manifest="$PWD/audit/winpe.sha256"
(cd "$media" && shasum -a 256 -c "$manifest") || exit 1
(
    set -e
    export OB_UC_EL2=timer OB_UC_IPI=multi OB_TIMER_PARK=1
    python3 -B tests/test_psci_gic.py 8 "$multi" "$mu" "$fd42" "$acpi"
    python3 -B tests/test_mu_efi.py --flat "$media" "$multi" "$mu" "$fd42" "$acpi"
    python3 -B tests/test_mu_efi.py "$media" "$multi" "$mu" "$fd42" "$acpi"
    python3 -B tests/test_mu_efi.py --kernel "$media" "$multi" "$mu" "$fd42" "$acpi"
)
~~~

`--flat` vérifie le refus du volume sans GPT. Le test standard s’arrête après les trois ouvertures. `--kernel` poursuit jusqu’au premier bloc du noyau avec un délai hôte supplémentaire de 150 secondes. Le profil de contrôle est lié au WIM et au placement de `winload.efi` observés. L’adresse virtuelle du noyau peut varier.

Les six tests de structure sont inclus dans `sh scripts/test.sh`. Pour ajouter le test GPT court à `scripts/test-lab.sh`, fournir `OB_MU_WINPE="$media"` et `OB_MU_FD42="$fd42"` en plus des paramètres du profil `OB_MU_MULTI`.
