# Journal

## 30 décembre · Premier essai à huit CPU sous m1n1 et Mu

Ajout de `--octa` pour la phase 1 et les premiers pilotes. Les liaisons IPI distinguent l’emplacement hôte et la route Apple entre grappes. Les tests sans média couvrent désormais huit compteurs, deux modes de pile et le masque du SPI 857 depuis le CPU 4. Le [démarrage Windows](TESTS.md#winpe-octa) reste partiel.

## 30 décembre · Session USB guidée sur quatre CPU et diagnostic de sacdrv

La [saisie prolongée](TESTS.md#winpe-quad-guide) a validé six réponses et 98 rapports après une première tentative interrompue pour deux lettres doublées. Le banc sert les lectures HID entre les tours des moteurs. Il peut effacer une répétition reconnue avant de retaper la ligne. Le contrôle `--drivers` accepte deux ou quatre CPU et relève le retour du chargeur pour `sacdrv` ainsi que la présence de SPCR. Le primaire termine un éventuel piège EL2 avant l’arrêt demandé par un secondaire.

## 30 décembre · Pilotes et clavier USB à quatre CPU

Le [scénario prolongé](TESTS.md#winpe-quad-usb) suit les acquittements d’IPI du CPU 2 à partir de `IoInitSystem`. Les quatre minuteurs ont progressé pendant chacune des trois commandes. Le contrôle automatique a vérifié 44 rapports HID, les trois réponses et le retour de l’invite. Régressions réussies avec 113 tests Python et 41 contrôles C.

## 30 décembre · Première grappe de quatre CPU dans Windows PE

Le [profil `--quad --phase1`](TESTS.md#winpe-quad) relie chaque nouveau moteur aux CPU déjà actifs sans réinitialiser leurs compteurs. Trois appels PSCI ont permis d’atteindre `IoInitSystem` en émulation. Hors Windows, la sonde vérifie aussi un ordre d’admission différent et quatre compteurs en mémoire partagée.

## 30 décembre · Saisie guidée à deux CPU

Le [test interactif](TESTS.md#winpe-guide) mesure séparément l’attente et l’exécution des commandes. Il rejette une réponse sans activité d’un CPU, sans acquittement USB ou avec des rapports incomplets. Les six réponses ont été vérifiées en émulation avec deux corrections et une reprise après 74 secondes de pause.

## 29 décembre · Maintien des deux CPU dans Windows PE

Le [mode `--dual`](TESTS.md#winpe-dual-run) répartit le temps entre deux moteurs après le retour de PSCI. Le banc partage les fenêtres mémoire et le contrôleur XHC1, invalide les traductions locales à chaque tour et cède la main pendant un WFI. Le profil m1n1 dédié accepte la configuration du SPI USB depuis un secondaire en ligne et conserve la livraison sur le primaire. Windows PE a répondu à `ver`, `cd` et `echo test 6040` avec deux CPU actifs. Les 107 tests Python et 41 contrôles C passent.

## 29 décembre · Premier démarrage secondaire demandé par Windows PE

Le [profil `--dual-entry`](TESTS.md#winpe-dual-entry) active deux GICC en RAM et partage la mémoire entre deux moteurs ARM64. Il vérifie l’entrée du CPU 1 et la reprise du CPU 0 dans le mode initial. La sonde sans média couvre EL1t et EL1h et relit le calcul du secondaire.

## 29 décembre · Saisie interactive sur XHC1

Le [clavier USB](TESTS.md#mu-hid) reçoit les lignes au fil de la session sur le média original. Le test vérifie l’effacement d’une faute, la lecture du répertoire et la dernière invite. Une commande composée refusée ne consomme aucun emplacement.

## 29 décembre · Trois commandes Windows PE via XHC1

Le [scénario USB](TESTS.md#mu-hid) a terminé avec le code 0 sur l’image d’origine. Après les deux premières réponses, `echo test 6040` a affiché `test 6040` puis rendu la main. Les 44 rapports de touches sont conformes. Les 26 tests du moteur WinPE et le retour de la sonde UEFI au shell ont également réussi.

## 29 décembre · Premières réponses au clavier USB sous Mu

Validation visuelle de `ver` et `cd` dans le même Windows PE avec le WIM d’origine. Après les répétitions de caractères de la troisième ligne, modification du délai de relâchement et ajout des régressions sur la file de rapports et la temporisation. Les 73 tests Python hors média et 41 vérifications en C passent.

## 29 décembre · Clavier HID sur le profil USB de Mu

Ajout du clavier USB virtuel, des files EP0 et interrupt IN, de la sonde UEFI et du profil WinPE monocœur `--usb` avec XHC1 et le SPI 857. Le test vérifie les touches et les réponses dans le framebuffer de la VM sans modifier le WIM. [État des validations](TESTS.md#mu-hid).

## 29 décembre · Interruption xHCI dans Mu

Ajout du profil m1n1 de laboratoire qui réutilise la route statique 857, de la sonde UEFI et du modèle réduit du contrôleur. Vérification du chemin de commande et des interruptions normales, retardées ou masquées. Neuf tests hors média ajoutés. Le profil WinPE reste distinct.

## 29 décembre · Clavier USB virtuel de Windows PE

Ajout du profil QEMU avec Pixman, des frappes USB par QMP et de la vérification des réponses sur la sortie vidéo. Trois commandes automatiques et six interactives ont réussi sans modifier le WIM. Huit tests hors média ajoutés. Le profil cible Mu reste inchangé.

## 29 décembre · Réponses sur plusieurs lignes dans Windows PE

- Passer de 5 à 16 commandes et vérifier les inventaires de trois filtres de `dir /b` sur le WIM épinglé.
- Garder l’écho et les réponses dans le tampon pendant le défilement. Mesurer le déplacement de la fenêtre et contrôler le retour à l’invite.
- Rejouer les captures après correction de la dernière ligne visible. Conserver un mode distinct pour le diagnostic de démarrage.
- Vérifier les 16 commandes, les 48 lignes de réponse, les 56 lignes de défilement et les 292 reprises WFI sur un seul cœur émulé.

## 29 décembre · Terminal WinPE et réveil du cœur émulé

- Ajouter `--interactive` pour saisir une ligne depuis le terminal du banc et lire la réponse de la console Windows. Contrôler chaque ligne côté hôte et invité.
- Étendre la simulation du registre Apple des minuteurs aux accès rencontrés pendant la reprise de m1n1. Tester les six séquences de lecture, modification et écriture.
- Reproduire sur une échéance de 500 ms la sortie anticipée du moteur pendant WFI. Allonger l’attente bornée du seul profil WinPE et conserver la possibilité d’arrêt.
- Ajouter huit tests Python du terminal, vingt contrôles C et trois tests du moteur.
- Vérifier cinq réponses dans la même session Windows PE et 357 reprises WFI sans perte.

## 29 décembre · Première commande Windows PE ARM64

- Retrouver l’invite après `wpeinit` sur le média d’origine. Porter la limite du témoin à 1 300 s après un succès à 1 096,4 s.
- Ajouter `--keys` et une sonde ARM64 sur copie temporaire. Vérifier le retour nul de `wpeinit`, l’écho de `ver`, la réponse 10.0.26100.1 et le retour à l’invite.
- Reconnaître le curseur complet de 8 × 4 pixels de la capture. Refuser les fragments et les anciennes invites. Vérifier le témoin négatif et les deux nouvelles captures.
- Tester l’arrêt par fichier sur une boucle AArch64. Valider 29 tests Python, 17 scénarios C, 18 tests du moteur et le contrôle de PPI 17.

## 29 décembre · Détection de la dernière invite WinPE

- Refuser une ligne suivie de texte et réinitialiser la comparaison au démarrage d’un nouveau programme de console.
- Horodater les demandes de création depuis l’entrée du noyau. Signaler les programmes observés à l’arrêt.
- Traiter Ctrl+C et le fichier STOP de la session depuis un fil de surveillance. Conserver la capture de fin du diagnostic NT.
- Isoler dix contrôles sans Unicorn ni média Microsoft. Ajouter la relecture hors ligne d’un BMP produit par l’émulateur.
- Vérifier les dix contrôles de console et les six du disque virtuel sur GitHub. Les seize ont réussi au commit `fb537dc`.

## 24 décembre · Affichage du shell Windows PE

- Suivre les demandes de création de `winpeshl.exe`, `Conhost.exe`, `cmd.exe` et `wpeinit.exe`.
- Distinguer visuellement la commande de démarrage et le retour à une invite vide dans le framebuffer de la VM. Garder les captures locales hors Git.

## 24 décembre · Mémoire, interruptions en attente et pilotes de démarrage

- Limiter la banque haute du profil WinPE à 1 792 Mio et tester que la fenêtre basse reste isolée.
- Reproduire une PPI 17 en attente au point de contrôle de HCR_EL2 et laisser Mu terminer son traitement avant la comparaison intégrale.
- Déclarer XHC1 absent dans la DSDT émulée du profil monocœur. Contrôler les retours du stockage et de `IopInitializeBootDrivers`.
- Acheminer le piège WFI vers m1n1 dans le moteur WinPE. Surveiller les réveils, les tentatives de création de processus et les appels système depuis EL0.

## 24 décembre · Réarmement du minuteur virtuel

- Séparer l’acquittement de la ligne FIQ par EL2 du masque CNTV lu par Windows dans le modèle Unicorn sans VHE. Conserver le masque explicitement posé par l’invité.
- Vérifier les lectures et écritures AArch64 sur les deux niveaux et suivre les acquittements au-delà des trois premières interruptions. Réserver un budget d’interruptions à NT après la sortie du chargeur.
- Corréler les appels et retours du chargement des pilotes intégrés avec le pointeur de pile. Afficher seulement le nom du service quand il est lisible.

## 24 décembre · Premières exceptions Windows PE sur le primaire émulé

- Isoler le moteur WinPE. Livrer les exceptions synchrones à EL1 et les défauts de traduction du vGIC à m1n1. Séparer la RAM basse de la RAM haute dans ce profil.
- Ajouter la découverte du GICv3, les priorités par octet et CNTV sur la PPI 18. Conserver CNTP sur la PPI 17 et rétablir le calcul du décalage du compteur de cycles dans le moteur.
- Contrôler les retours du distributeur, de l’horloge et de la mise à zéro. Déclarer un seul CPU actif dans la MADT en RAM, garder le témoin à douze CPU et suivre la phase 1 jusqu’au début du chargement des pilotes. [Diagnostic et limites](audit/winpe-nt.md).

## 24 décembre · Mu 42 bits et disque virtuel Windows PE ARM64

- Compiler Mu avec les adresses du vGIC et de la MADT intégrées. Contrôler le FD chargé avant l’entrée de Mu et conserver le témoin UART précédent.
- Construire le disque FAT32 en RAM avec une partition système EFI et les deux tables GPT. Comparer avec le volume direct.
- Vérifier le chargement de `BOOTAA64.EFI`, les trois ouvertures et [le transfert au noyau](TESTS.md#winpe) après `ExitBootServices`. Aucun binaire Microsoft distribué ni démarrage physique.

## 24 décembre · PSCI et GICv3 sous charge à douze cœurs

- Réunir la sonde PSCI du shell, les minuteurs privés et deux sources de SGI. Ajouter un profil de laboratoire pour les écritures distantes de priorité et d’activation des SGI.
- Conserver les opérations atomiques dans le moteur parallèle et connecter les routes après restauration des contextes. Contrôler les IPI indépendamment des SGI livrées.
- [Deux retours au shell](TESTS.md#psci-gic) après 12 et 60 secondes de charge. Images m1n1 reproduites deux fois. Aucun lancement de Windows PE ni déploiement matériel.

## 24 décembre · sélection GICv3 par Mu et SGI

Le [profil SGI](audit/gicv3-sgi.md) confie à m1n1 la lecture d’identification du contrôleur par DXE et permet les écritures GICR locales. La [sonde EFI](port/sgi_probe.c) utilise ICC_SGI1R pour les envois ciblés, la diffusion et la livraison locale. La conversion entre indice ACPI et emplacement hôte couvre les cœurs 10 à 13. [111 contrôles ciblés](TESTS.md#gicv3-sgi) en émulation.

## 24 décembre · IPI et registres système GICv3

Le [profil optionnel](audit/ipi-icc.md) ajoute le transport des IPI rapides entre moteurs Unicorn et le rendez-vous déclenché par le primaire dans m1n1. Le vGIC conserve les interruptions masquées et isole l’activation du groupe 1 par cœur. La sonde EFI retarde la livraison du PPI et du SPI sur le primaire. Les [106 contrôles](TESTS.md#ipi-icc) incluent huit nouveaux cas et documentent une expiration prématurée.

## 24 décembre · rendez-vous en EL2 et adresses hautes

Le [profil sync42](audit/sync42.md) ajoute une séquence de changement de page pilotée par m1n1 sur sortie volontaire et la lecture de GICR_TYPER depuis la sonde EFI. Le générateur Mu accepte `--gic42`. Les [98 contrôles](TESTS.md#sync42) comprennent les deux profils d’adresses. La VM de compilation n’étant pas disponible, la simulation utilise une copie du FD en RAM.

## 24 décembre · mémoire partagée et distributeur virtuel

Le profil optionnel `OB_HV_DIST=1` ajoute les confirmations d’arrêt et d’invalidation sur douze CPU et traite les accès GICD de Mu en EL2. La première écriture de cible à +0x820 est maintenant prise en charge. La [sonde EFI](port/irq_probe.c) vérifie la fermeture et la réouverture du distributeur ainsi que les priorités. [56 contrôles ciblés](TESTS.md#memory-vgic) ont réussi en local. Aucun changement de la configuration de démarrage du Mac.

## 23 décembre · reprise après attribution de la pile

La [commande de calcul](audit/lock-recovery.md) distingue réservation et validation finale. Le CPU 3 peut remplacer un propriétaire bloqué pendant la restauration. Le CPU 4 vérifie le résultat sous le même verrou que la commande. Cinq nouveaux essais couvrent la perte durable, le retour tardif, la concurrence entre validation et révocation et une pause après validation. Les [67 contrôles ciblés](TESTS.md#command-recovery) ont réussi.

## 23 décembre · relève sans arbitre fixe

La commande de laboratoire [réserve la pile par comparaison et échange](audit/arbiter.md). Le CPU 0 termine de façon autonome. Les CPU 1 à 3 peuvent prendre la relève après 2, 3 et 4 secondes sans progression. Cinq essais couvrent la perte du CPU 2, le triple gel, les deux côtés de la réservation et la restauration du pointeur de pile.

## 23 décembre · commande UEFI et perte des deux premiers CPU

La [variante `--command`](BUILD.md#build-command) ajoute une commande de calcul avec reprise par lots. Le CPU 2 attribue la console au CPU 0, au CPU 1 ou à lui-même. Les [cinq essais](audit/command-recovery.md) couvrent la fin normale, un gel simple, un double gel, les retours tardifs et la perte du minuteur du premier remplaçant. La variante `--failover` reste disponible. Les [58 contrôles ciblés](TESTS.md#command-recovery) ont réussi.

## 23 décembre · relève du shell par le CPU 1

La [sonde de relève](audit/shell-failover.md) sauvegarde son contexte avant la charge. Le CPU 1 peut terminer la sonde, répondre à une commande du shell puis en traiter une deuxième après le retour tardif du CPU 0. Le nouveau profil m1n1 coupe CNTP avant le retrait de chaque secondaire qui revient en EL2. Les [59 contrôles ciblés](TESTS.md#shell-failover) passent en émulation et sur le banc local. La relève reste limitée à la boucle préparée.

## 23 décembre · limite de temps du banc Mu

Après un second arrêt pendant CPU_ON, le banc utilise un chronomètre hôte séparé et attend la fin de son fil avant la reprise du primaire. Le [contrôle de la limite hôte](tests/test_watch_deadline.py) réussit sur une boucle infinie suivie d’une nouvelle entrée. Les délais de l’invité restent inchangés.

## 23 décembre · gels et pannes successives en charge

La sonde EFI mesure séparément les progrès du calcul et des interruptions. Les onze gestionnaires secondaires surveillent le compteur du CPU 0. Les [sept nouveaux scénarios](TESTS.md#watch-primary) couvrent les retraits successifs, le gel complet, le retour en EL2 après expiration et la défaillance du primaire. Un gel persistant du primaire termine le test sur les mesures des secondaires, sans annoncer de retour au shell. Les 60 contrôles ciblés ont réussi après relance. Le diagnostic d’un arrêt avant la première interruption a été enrichi.

## 23 décembre · pannes simultanées et confirmation tardive

La sonde EFI garde un délai et un journal par cœur. Elle continue à interroger PSCI après expiration sans répéter la demande d’arrêt. Ajout du marqueur `OB_MU_TIMER_LATE` et de la [campagne multicœur](TESTS.md#timer-multi). Le banc mesure désormais aussi l’écart entre les interruptions du primaire. Le profil m1n1 et le FD de Mu sont inchangés. Les 63 contrôles ciblés ont réussi.

## 23 décembre · détection et retrait en charge

Le moteur de laboratoire réévalue le signal de minuteur tant que l’échéance est atteinte et la source démasquée. La nouvelle sonde EFI surveille les acquittements du PPI 17 et la progression des calculs. Elle interroge PSCI après la demande d’arrêt et distingue le retrait confirmé du délai dépassé. Ajout des [essais de perte, de panne et de signal retenu](TESTS.md#timer-watch). Le contrôle PSCI distingue l’affinité hors ligne du domaine encore alimenté.

## 23 décembre · onze démarrages PSCI et douze minuteurs sous charge

Ajout de `--timer-load` à la sonde EFI et d’un [test depuis hv_init](TESTS.md#psci-timer) avec les onze entrées secondaires et 50 appels SMC. Correction de la vérification des échéances dans les boucles de calcul du moteur `--timer`. Contrôle du réarmement par cœur, des douze sommes finales et des états PSCI actifs. Charge de 181,00 s terminée en émulation, 48 204 PPI 17 acquittés, retour au shell. Les 158 contrôles ciblés ont réussi.

## 23 décembre · minuteur local et interruptions concurrentes

Ajout du profil facultatif `OB_HV_TIMER` et du moteur `--timer`. hv_init autorise le compteur et le minuteur hors VHE. Le vGIC reçoit le PPI 17 sur chaque cœur admissible. L’interface GICC conserve un seuil de priorité propre à chaque cœur. Cinq nouveaux démarrages couvrent la saisie série, le réarmement, la livraison simultanée immédiate ou différée et le témoin sans événement. [125 contrôles ciblés](TESTS.md#hv-timer) réussis en émulation. Les deux constructions m1n1 sont identiques.

Après un arrêt isolé du primaire en mode différé, le banc prépare les moteurs avant hv_start et synchronise leur départ après l’activation des deux sources. Le diagnostic d’un retour prématuré du primaire inclut son adresse et les étapes déjà franchies.

## 23 décembre · livraison autonome depuis hv_start

Le profil OB_HV_IRQ associe la source fictive 601 au SPI 89 dans m1n1 et traite les accès GICC de Mu en EL2. La variante Unicorn --irq fournit la ligne IRQ et huit registres de liste au CPU. Ajout de trois démarrages sur une machine unique avec livraison immédiate, livraison retardée par Mu et expiration sans source. [120 contrôles ciblés](TESTS.md#hv-irq) réussis. Les deux constructions m1n1 sont identiques. Aucun essai physique.

## 23 décembre · interruption de niveau reçue par Mu

Le profil facultatif OB_AIC_RELAY intègre le relais au vGIC de m1n1. Il réserve le registre de liste sélectionné, conserve la demande en cas de saturation et limite le démasquage au bon EOIR. Ajout de la sonde EFI et du témoin sans événement. [82 contrôles ciblés](TESTS.md#aic-relay) réussis. Aucune modification du démarrage du Mac.

## 23 décembre · rendez-vous sous charge et relais AICv3

Ajout du profil facultatif OB_RV_MIXED pour les absents en états COMMITTED et STOP_REQUESTED. Essai prolongé avec Mu en émulation puis trois blocages injectés. Ajout du modèle ARM64 de relais d’une interruption de niveau et du suivi de la fin d’interruption. Les [123 scénarios ciblés](TESTS.md#rv-mixed) incluent onze cas nouveaux. Aucun déploiement matériel.

## 23 décembre · commandes en cours et interruptions désordonnées

Ajout du profil optionnel OB_PSCI_INFLIGHT et de six scénarios. Vérification des deux commandes de préparation à leur entrée et à leur retour. Quatre annulations sur le banc EL2 et trois FIQ tardives sous Mu en émulation. Les [87 scénarios ciblés](TESTS.md#psci-inflight) passent. Le README de main présente désormais les jalons et renvoie vers le suivi de develop. Aucun changement de code sur main.

## 23 décembre · arbitrage CPU_ON et réception tardive

Correction de la course OFF → DENIED sur un [profil expérimental](audit/psci-parallel.md). Réservation atomique par cible, contrôle des commandes annulées après acquittement et vérification de la quarantaine entre les commandes SMP. Ajout des essais natifs, des scénarios EL2 et du parcours Mu avec dix SMC simultanés puis une FIQ tardive. 81 contrôles ciblés réussis. Aucun déploiement matériel.

## 23 décembre · Mu complet et quarantaine EL2

Ajout du [banc combiné](tests/test_mu_combined.py) et du [correctif optionnel](port/rendezvous_quarantine.patch). Les anciens profils gardent leurs adresses. L’attente facultative peut rendre la main au shell. En cas d’expiration obligatoire avec uniquement des secondaires en attente d’arrêt, la nouvelle variante isole l’invité. Les ressources du cœur absent restent réservées. Régression de 309 contrôles réussie et 10 essais de quarantaine réussis séparément. Aucun déploiement matériel.

## 23 décembre · essai de rendez-vous facultatif

Le [correctif désactivé par défaut](audit/hv-rendezvous.md) retarde la publication de la cible du débogueur et revérifie le rendez-vous avant le retour rapide de FIQ. Ajout du banc C pour les refus, les réponses manquantes et les tentatives suivantes.

## 21 décembre 2026 · v0.2 en développement

Création du dépôt externe et des répertoires isolés. Inspection en lecture seule du matériel. Audit Web et consignation des limites réseau. Ajout de la sonde filtrée, du profil C, des scripts de collecte, de compilation et de comparaison Git. Environnement Python auxiliaire local. Production des deux objets ARM64 et de la bibliothèque de test. Neuf tests réussis. Aucun changement de partition, sécurité, firmware ou démarrage.

## 21 décembre · deuxième passe

Huit clones reçus. Contrôle des SHA, comparaison des graphes Git isolés, inspection des branches pilotes, compilation partielle dans build, ajout des scripts reference.sh, compare-build.sh et deps.sh. Correction de l’extraction AGX pour inclure les sources partagées. Aucun changement dans les clones, aucun paquet installé globalement.

## 22 décembre 2026

Correction du message de cache absent dans deps.sh, extraction locale Rust et LLVM, compilation Cargo hors ligne sous un alias temporaire du volume, liaison et contrôle de deux constructions du m1n1 par défaut. Ajout du contrôle des empreintes. Aucun déploiement.

## 22 décembre · premiers essais v0.3

Trois variantes release J313 compilées. Correctif T6040 isolé dans une copie de construction. Deux compilations identiques et contrôle des rôles. Tests de cohérence mémoire, ACPI et GICR. Récupération des dépendances Mu disponibles et inventaire séparé de la révision antérieure. Voir audit/port.md.

## 22 décembre · Mu et ACPI

Récupération des dépendances de deuxième niveau, extraction isolée, compilation native BaseTools, compilation croisée de trois tables, assemblage et validation d’un volume non amorçable. Préparation de Lima et des scripts Linux sur le SSD. Le démarrage VZ est bloqué dans la session de l’agent.

## 22 décembre · validation de la compilation J313

Compilation réussie du firmware de repli dans Ubuntu ARM64 depuis Terminal. Contrôle du fichier FD, de l’en-tête du volume et des tables MADT, PPTT et GTDT après décompression. Les 19 tests hôte passent. Aucun essai de démarrage du firmware.

## 22 décembre · topologie J614sAP

Ajout du relevé CPU filtré, d’une conversion bidirectionnelle en C, de tables expérimentales à 12 vCPU et des tests croisés avec le décodeur vGIC. Aucune modification du firmware de référence.

## 22 décembre · disposition PCIe

Sonde filtrée du contrôleur apcie0, modèle des descripteurs en C, tests de cohérence avec les deux versions amont et compilation croisée. Aucun accès aux registres PCIe.

## 22 décembre · émulation de fonctions ARM64

Compilation locale d’Unicorn, ajout du contrôle des affinités inverses et de sept tests en mémoire. Les deux compilations m1n1 du laboratoire reproduisent les mêmes résultats. Aucun changement dans les clones, le firmware ou la configuration du Mac.

## 22 décembre · sélection SGI

Ajout du calcul séparé des masques de destination invités et matériels dans port/sgi.c et de quatre essais en émulation. Le banc compile désormais les routines C de laboratoire avec les avertissements traités comme erreurs. Aucune interruption matérielle émise.

## 22 décembre · routage des interruptions

Ajout du décodeur IROUTER, de la file de bits SGI de test et de six essais en émulation. Contrôle du chemin AIC sur trois versions simulées et vérification de la compatibilité du nœud réel en lecture seule. La fonction du fork reste sans effet pour AIC v3.

## 22 décembre · associations DART et SART

Ajout de la sonde en lecture seule, du profil filtré et de six tests hors ligne. Identification du chemin distinct du stockage interne et des hypothèses J313 qui restent à traiter.

## 22 décembre · sonde EFI ARM64

Construction d’une application EFI et d’un volume non amorçable avec les tables du prototype. Exécution du point d’entrée sur données synthétiques en mémoire haute. Ajout des empreintes, de sept contrôles et des limites de la simulation.

## 22 décembre · premier démarrage EDK2 générique

Compilation de QEMU TCG sur le SSD externe et reconstruction hors ligne. Ajout du programme UEFI de publication, d’un disque FAT virtuel en lecture seule et de tests de retrait après interruption. Comparaison des affinités avec la MADT de la VM à 12 vCPU. Aucune modification du Mac ou des clones amont.

## 22 décembre · affinités des CPU invités

Ajout du convertisseur bidirectionnel par UID ACPI, liaison avec le calcul des cibles SPI dans l’application EFI et sept contrôles locaux. Lecture de la copie publiée dans la XSDT pendant le test à douze vCPU.

## 22 décembre · services UEFI et démarrage multicœur

Ajout des sondes RNG, TCG2 et MP Services à l’application de laboratoire. Compilation d’un programme de test EL1 pour QEMU virt avec une pile par vCPU et lancement par PSCI. Ajout du contrôle des douze réponses et du témoin à onze vCPU. Aucun appel de démarrage sur le matériel du Mac.

## 22 décembre · vérification des dépôts et livraison SGI

Ajout du contrôle explicite de onze références Git et de sa procédure de revue. Réutilisation de deux tests m1n1, comparaison des affinités avec Asahi et extension du banc PSCI avec le GICv3 de QEMU. Ajout d’une erreur de ciblage volontaire dans un ELF séparé. Aucun changement de révision de compilation ni de firmware sur le Mac.

## 22 décembre · décodeur m1n1 et vecteur IRQ

Réutilisation sélective de hv_sgi_target à la révision 896c1cba dans les deux bancs ARM64 et ajout de la branche spécialisée à la veille. Correction des listes vides et plages non représentées. Reprise des tests de priorité et d’état des registres de liste. Compilation et essai du gestionnaire IRQ EL1 sous QEMU avec deux émetteurs secondaires, réactivation avant EOI et témoin d’ordre inversé. Les API GitHub du fork Mu et de microsoft/mu_basecore renvoient toujours HTTP 422 pour 636ae5d4. Aucun changement du firmware de référence ou de la configuration du Mac.

## 22 décembre · shell Mu et diagnostic ACPI en mémoire

Exécution du FD J313 dans Unicorn avec MMU active. Variante temporaire à douze entrées CPU, adaptation AML et FFS, support FAT16 avec startup.nsh et double lecture ACPI depuis la sonde et l'hôte. Le contrôle négatif reste sur le FD intact. Aucun firmware modifié sur disque.

## 22 décembre · profil Mu recompilé pour le laboratoire J614sAP

Correction des noms ADT discontinus et génération de cinq sources Mu pour douze cœurs et trois clusters. Compilation dans une copie isolée de la VM de référence, puis exécution directe du résultat sous Unicorn. Lecture des ressources HOB et comparaison avec le témoin à huit réservations. Les 109 contrôles passent. Aucun déploiement matériel.

## 22 décembre · variante UART de laboratoire

Ajout d’une sixième source optionnelle au profil Mu, de deux tests de régression et d’un essai de saisie par UART avec interruption simulée. La construction de l’image a réussi. Le shell reçoit la commande par UART et lance la sonde après Entrée. Les 112 contrôles passent en laboratoire.

## 22 décembre · premier transfert assisté m1n1 → Mu en émulation

Exécution de la relocalisation, du calcul des adresses et de la séquence finale de hv_start dans le binaire m1n1 T6040 de laboratoire. Passage EL2h → EL1h par ERET, lancement du shell et contrôle ACPI via la liaison série. Ajout de huit tests et d’un démarrage, soit 121 contrôles réussis. La traduction de second niveau reste désactivée.

## 22 décembre · Mu avec traduction mémoire de second niveau

Exécution de hv_pt_init et hv_map_hw dans le binaire de laboratoire, redirection de la première page ADT et contrôle de la fenêtre basse. Les tests de lecture, d’écriture et d’exécution hors plage observent les exceptions attendues. Le shell charge la sonde ACPI avec la traduction active. La suite passe de 121 à 133 contrôles réussis.

## 22 décembre · reprise après une faute de traduction EL2

Ajout d’une variante locale d’Unicorn, d’un gestionnaire AArch64 de laboratoire et de douze tests. Le septième démarrage Mu vérifie le retour à l’instruction de lecture, la conservation du contexte et le shell après la sonde ACPI. Les 146 contrôles réussissent en configuration complète. Les images du firmware restent inchangées.

## 22 décembre · suivi du portage dans le README

Le [README](README.md) regroupe l’état du banc, les critères par version, les défauts observés et les prochaines vérifications. Il distingue les neuf tests locaux des 146 contrôles de la configuration complète avec reprise EL2. Aucun changement de code ni de firmware.

## 22 décembre · redirection de la page des paramètres de Mu en cours d’exécution

Ajout du retrait de la traduction, de l’invalidation du TLB et de la publication de la nouvelle page dans le gestionnaire de laboratoire. Sept essais ARM64, deux lectures comparées dans PrePi et un huitième démarrage Mu portent la suite à 156 contrôles réussis. Le README distingue le résultat sur un seul cœur du travail restant sur hv_exc_sync.

## 22 décembre · reprise par le gestionnaire synchrone de m1n1

Intégration de hv_exc_sync et hv_handle_dabort au banc EL2 sur le modèle ARM64 MAX. La réparation de laboratoire intervient sous le verrou de m1n1. Les témoins reproduisent la page absente et la répétition du défaut de permission. Neuf tests et un démarrage Mu supplémentaires portent la suite à 166 contrôles réussis. Le README indique les limites du proxy et des registres simulés.

## 22 décembre · arrêt de l’invité sur refus de mémoire en EL2

Le [profil t6040-stop](audit/mu-stop.md) intègre la reprise dans m1n1 et réutilise la quarantaine amont. Deux compilations concordent. Onze tests supplémentaires et un dixième démarrage Mu portent la suite à 178 contrôles réussis. Les pannes provoquées pendant le changement de page confirment l’arrêt sans reprise automatique ni restauration des traductions.

## 22 décembre · restauration de boot_args et reprise de Mu

Le [profil compilé](audit/mu-stop.md) restaure les traductions avant de décider de la suite. Le mode 2 permet une nouvelle tentative après un refus de l’API de pagination. Les erreurs de permission ou de vérification restent terminales. Neuf tests et un démarrage Mu supplémentaires portent la suite à 188 contrôles. Les empreintes de t6040-stop et la procédure de compilation ont été mises à jour.

## 22 décembre · transfert depuis l’entrée de hv_start

Le [banc de démarrage](audit/mu-start.md) exécute hv_start depuis son entrée, initialise les structures du vGIC avec des paramètres synthétiques et vérifie la séparation des deux ADT. Onze tests et un démarrage de Mu supplémentaires portent la suite à 200 contrôles. Le README identifie la configuration T6040 manquante dans le vGIC et le contrôle du retour de hv_map_hw à intégrer dans m1n1.

## 22 décembre · vGIC T6040 et initialisation de l’hyperviseur

Le profil t6040-stop configure les bases et les douze affinités du vGIC, vérifie la publication de l’ADT hôte et met le CPU en quarantaine en cas d’erreur. Le [parcours depuis hv_init](audit/mu-init.md) atteint le shell de Mu en émulation avec les services de plateforme simulés. Les images du profil ont été reconstruites et leurs empreintes mises à jour. Treize tests supplémentaires et un démarrage de Mu portent la suite à 214 contrôles.

## 22 décembre · initialisation PSCI du T6040

Le [profil J614s](audit/mu-psci.md) exécute hv_psci_init dans m1n1 et contrôle les domaines, les affinités et les appels CPU_ON et AFFINITY_INFO. Les onze secondaires atteignent chacun une instruction EL1 dans un test séquentiel. Les deux compilations concordent. Quatorze nouveaux tests portent la suite à 228 contrôles. Les appels interprocesseurs sont simulés.

## 22 décembre · initialisation secondaire et attentes SMP

Correction de la lecture des symboles ELF et ajout de [six essais](tests/test_mu_secondary.py) au profil t6040-stop. Le banc partage sa préparation avec PSCI et exécute les deux commandes via la table SMP, y compris les boucles d’attente. Les onze passages séquentiels en EL1h réussissent. Une confirmation absente maintient le primaire en attente. La suite atteint 234 contrôles, avec treize démarrages de Mu en émulation.

## 22 décembre · appels PSCI depuis la sonde EFI

La [sonde du shell Mu](audit/mu-smc.md) appelle ArmCallSmc et vérifie le démarrage du CPU 11 par m1n1. Ajout du retour EFI_TIMEOUT, du contrôle d’arrivée tardive et de trois diagnostics de blocage SMP avant le retour du gestionnaire. Le modèle EL2 distribue SMC #0 et conserve le comportement initial pour SMC #1. Quatre nouveaux tests et deux démarrages portent la suite à 240 contrôles.

## 22 décembre · reprise des blocages SMP et essais multicœurs

Ajout du profil t6040-smp et de cinq attentes bornées dans le chemin PSCI. Le secondaire admis publie lui-même sa présence. La sonde EFI vérifie les refus, puis lance le CPU 11. Cinq nouveaux tests, deux démarrages Mu et deux scénarios QEMU portent la [suite à 249 contrôles](TESTS.md#smp-recovery). Le profil t6040-stop reste le témoin.

## 22 décembre · expiration de ON_PENDING et entrées simultanées sous Mu

Le profil t6040-pending vérifie le délai lors du tick, des SMC et de l’arrivée du secondaire. Ajout de six contrôles d’échéance et de deux démarrages Mu avec cinq moteurs secondaires. Correction d’une perte de mise à jour du masque en émulant l’indivisibilité de LDSETAL entre moteurs. La [suite complète](TESTS.md#pending-mu) passe à 257 contrôles.

## 22 décembre · onze entrées avec le primaire actif et contrôle après admission

Ajout du profil t6040-active, d’une seconde échéance et du contrôle final dans hv_enter_guest. Le CPU 0 poursuit la sonde Mu pendant le démarrage des onze secondaires. La sonde distingue une cible isolée, une publication PSCI retardée et une écriture EL1h manquante. Elle relit l’état si la confirmation arrive entre deux lectures. Huit tests directs et cinq démarrages portent le [total à 270 contrôles](TESTS.md#active-mu).

## 22 décembre · arrêt après autorisation et charge prolongée

Ajout local du [profil t6040-halt](audit/mu-halt.md). La sonde distingue un retrait confirmé d’une absence de réponse. Les douze moteurs ont progressé sur 168 intervalles. La régression est en pause et le contre-test sous charge reste à exécuter.

## 23 décembre · régression multicœur

Les [282 contrôles](TESTS.md#halt-mu) passent. Le banc détecte le CPU 11 figé en cours de calcul. Les essais courants espacent les tranches de travail des secondaires pour limiter la charge du Mac.

## 23 décembre · relance ciblée en EL2

La variante facultative relance une seule fois les secondaires encore en attente d’arrêt. La durée maximale en tours reste inchangée. Deux images identiques, quinze contrôles C et sept essais ARM64 vérifient le changement de CPU, la réponse tardive, l’absence de réponse et le retour rapide des FIQ.
