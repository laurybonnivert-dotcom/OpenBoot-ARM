# OpenBoot ARM · 30 décembre 2026

**Huit CPU en émulation.** [Sept admissions PSCI](TESTS.md#winpe-octa) et retour de `KeStartAllProcessors` observés. Un premier essai atteint la fin de la calibration mémoire puis expire. La connexion au second essai a été perdue. L’entrée dans `IoInitSystem`, le chargement des pilotes et la console restent à vérifier à huit CPU. Conserver cette étape sur la branche de test.

**Console à quatre CPU.** Le [démarrage avec XHC1](TESTS.md#winpe-quad-usb) a franchi le chargement du stockage et des pilotes système, le retour de `IoInitSystem` et le passage en mode utilisateur. Le CPU 3 a configuré le SPI USB reçu par le CPU 0. Le CPU 2 n’avait plus d’IPI en attente à l’arrêt. Trois réponses vérifiées au clavier USB. La [saisie guidée](TESTS.md#winpe-quad-guide) a ensuite vérifié six réponses après deux pauses. Le retour du chargeur pour `sacdrv` est isolé. Le rôle exact de la configuration EMS reste à vérifier.

**Phase 1 à quatre CPU.** Le [profil de phase 1](TESTS.md#winpe-quad) active les quatre premiers GICC en RAM. Windows effectue trois appels `CPU_ON` 64 bits. Chaque secondaire retrouve son contexte, entre dans le code invité et acquitte son minuteur. La sonde s’arrête à l’entrée dans `IoInitSystem`. Ce témoin court désactive XHC1.

**Clavier interactif à deux CPU.** [Six réponses](TESTS.md#winpe-guide) avec le WIM d’origine, après deux corrections et une pause de 74 s. Chaque commande a fait progresser les deux compteurs de PPI 18. Le banc a vérifié les glyphes et 98 rapports HID. La saisie reste limitée au menu du profil anglais.

**Windows PE, deux moteurs.** Le [suivi à deux CPU](TESTS.md#winpe-dual-run) prolonge le [premier appel CPU_ON](TESTS.md#winpe-dual-entry). La phase 1 atteint `IoInitSystem`. Les deux CPU reçoivent des PPI 18 et des SGI. Un processeur secondaire admis peut configurer la priorité et l’activation du SPI 857, livré au primaire. À 1 423,2 s depuis NT, le banc relève une invite stable après `wpeinit`. Les 44 rapports USB ont produit trois réponses vérifiées. Les deux compteurs de minuteur progressent encore entre la deuxième et la troisième réponse.

**Clavier HID sous Mu.** Sur le [banc combiné](TESTS.md#mu-hid), l’application UEFI a lu les descripteurs puis les rapports d’appui et de relâchement de V. Windows PE a lu le descripteur de rapport, demandé des lectures et piloté les voyants. Après correction du relâchement des touches, les trois commandes `ver`, `cd` et `echo test 6040` ont rendu la main via XHC1 avec le WIM d’origine. Les 44 rapports et les 93 interruptions ont été vérifiés. Scénario automatique monocœur. Le mode `--usb-interactive` a ensuite vérifié cinq réponses, dont une après correction avec Retour arrière. Le choix reste limité à quatre commandes connues sur le média anglais.

**Contrôleur xHCI sous Mu.** Le [banc 42 bits](TESTS.md#mu-xhci) a validé la première commande No-Op, son événement en mémoire et la route de niveau 857 dans m1n1. Les trois démarrages du profil USB et les trois témoins GICv3 sur le SPI 89 reviennent au shell. Ce premier essai se limitait à une commande sans périphérique.

**Clavier USB virtuel.** [Six commandes interactives](TESTS.md#winpe-hid) ont rendu la main dans WinPE ARM64 sur QEMU virt avec EDK2 et un CPU. Ce profil emploie le WIM d’origine. Le scénario automatique vérifie aussi Retour arrière. Sous m1n1/Mu, le profil `--interactive` utilise une sonde de console sur une copie de travail et désactive XHC1.

**Défilement WinPE ARM64.** Le [test de seize commandes](TESTS.md#winpe-nt) a vérifié 48 lignes de réponse non vides et mesuré 56 lignes de défilement. Les deux dernières commandes ont été saisies séparément. La sonde a rendu `0x4f424b00`, le test a terminé avec le code 0 et la capture montre l’invite vide à 550 px. Pic résident de 2 900 Mio. Les sept formes de commande restent limitées au profil monocœur, sans pilote HID.

**Premier terminal WinPE ARM64.** Le [troisième essai du terminal](TESTS.md#winpe-nt) a validé cinq commandes en une session. Deux arrêts liés au réveil du cœur ont été reproduits puis corrigés dans le banc. Les 357 reprises WFI de cet essai sont complètes. La sonde a rendu `0x4f424b00`, le test a terminé avec le code 0 et la dernière invite vide est visible à 390 px. Ce premier terminal était limité à cinq lignes acceptées, quatre formes de commande et une ligne de réponse par commande. Aucune validation HID ni matérielle.

**Première commande WinPE ARM64 en émulation.** La sonde de console sur une copie de travail a enregistré un retour nul de `wpeinit`. Après les huit événements clavier, `cmd.exe` a affiché `Microsoft Windows [Version 10.0.26100.1]` et rendu la main. Le lecteur GOP retrouve l’invite à 198 px après correction de la détection du curseur. Pic résident de 3 268 Mio. Le WIM original conserve son empreinte. Seul le premier CPU est actif. Aucun pilote de clavier physique testé.

**Contrôle de la console.** La détection tient compte des lignes affichées sous l’invite, du curseur et des nouvelles fenêtres. Le test peut recevoir une demande d’arrêt sans lever d’exception dans les rappels Unicorn. Le lecteur BMP autonome permet de rejouer le contrôle sur une capture du banc. Les [16 tests sans média](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/actions/runs/52534856547) ont réussi. Les versions utilisées pour la construction restent inchangées malgré les évolutions d’Asahi m1n1 et de WatariBoot. Le 29 décembre, `--continue` retrouve l’invite vide après `wpeinit` à 1 096,4 s sur le WIM original. Le test STOP sur une boucle AArch64 rend le code 130.

**Windows PE en mode utilisateur.** Le [banc monocœur](TESTS.md#winpe-nt) a observé un retour nul des trois routines d’initialisation des pilotes et des E/S. Sur 71 appels au chargement intégré, 70 ont renvoyé zéro. Le refus de `sacdrv` n’a pas interrompu la séquence. À 620 secondes, la fenêtre de commande affichait `X:\Windows\System32>wpeinit`. Pic résident de 2 951 Mio. Le contrôleur XHC1 est absent du profil. Le test d’interruption PPI 17 a retrouvé la valeur complète de HCR_EL2 après acquittement par Mu.

**Windows PE ARM64 en émulation sur un CPU.** Mu recompilé pour le plan 42 bits valide sa MADT active. Le disque GPT permet de passer de `BOOTAA64.EFI` à `winload.efi`. Après `ExitBootServices`, le banc reconnaît [l’entrée du noyau](TESTS.md#winpe). La console multicœur de Windows et le matériel restent à vérifier.

**PSCI et GICv3 sous charge en émulation.** Les [deux essais combinés](TESTS.md#psci-gic) ont rejoint le shell. Sur 60,43 secondes, les 12 calculs progressent à chacun des 60 relevés. Les CPU 1 et 2 envoient simultanément les SGI 5 et 7 au CPU 11. Le CPU 3 effectue 45 écritures GICR distantes. La cible reçoit les 60 SGI attendues et son minuteur reste actif.

Les mesures de 12 et 60 secondes utilisent l’adaptation en mémoire du FD précédent. Le nouveau FD passe un essai séparé de huit secondes sur les douze cœurs. Les [limites du test](audit/psci-gic.md) incluent le transport IPI émulé et une seule cible de concurrence.

## 24 décembre · sélection GICv3

Le [pilote GICv3 de Mu](audit/gicv3-sgi.md) a pris en charge les IRQ du primaire dans le profil expérimental. La lecture de ID_AA64PFR0_EL1 arrive à m1n1. Le pilote utilise les registres système pour les acquittements. Les cinq nouveaux démarrages rejoignent le shell et portent le bilan à [111 contrôles ciblés](TESTS.md#gicv3-sgi).

Le profil utilise un FD adapté en mémoire et une lecture ID assistée dans PrePi. Les onze secondaires sont déjà admis. Le profil combiné ci-dessus reprend ces essais avec admission PSCI. Aucun déploiement matériel.

## 24 décembre · profil IPI et ICC

Le [profil IPI et ICC](audit/ipi-icc.md) passe [106 contrôles ciblés](TESTS.md#ipi-icc). En émulation, le primaire peut faire sortir les 11 secondaires sans appel de leur part. Une IPI manquante bloque le changement de traduction. La cause d’une expiration prématurée pendant une répétition reste à isoler.

Dans un essai séparé, la sonde EFI pilote le groupe 1 sur le primaire. Onze invités secondaires acquittent leurs minuteurs par les registres système GICv3. Le pilote de Mu conserve GICC et le FD reste adapté en mémoire. Aucun essai Windows PE ni démarrage physique.

## 24 décembre · profil coopératif

Le [profil 42 bits](audit/sync42.md) passe [98 contrôles ciblés](TESTS.md#sync42). m1n1 synchronise les sorties volontaires et les invalidations dans un invité de test. Mu retrouve séparément les douze redistributeurs par la MADT active. La compilation isolée de la MADT est vérifiée. Le FD complet utilisé en simulation est adapté en mémoire car Lima ne peut pas accéder à l’identifiant de session macOS. Le démarrage Windows PE reste à faire.

## Étape précédente du 24 décembre

Le [profil mémoire et vGIC](audit/memory-vgic.md) passe [56 contrôles ciblés](TESTS.md#memory-vgic). Deux constructions indépendantes donnent les mêmes images m1n1. Les 12 moteurs observent les changements de page avec arrêt coordonné par le banc. Mu pilote le distributeur 36 bits pour le minuteur privé et un SPI de niveau. Cette variante conserve la carte 36 bits.

v0.2 en cours. Les [jalons 0.3 à 0.5](README.md#plan-davancement) sont partiellement couverts en laboratoire. Les trois images m1n1 du profil release J313 sont compilées séparément. Deux compilations du prototype T6040 ont donné les mêmes images. 309 contrôles de régression réussis, puis 10 essais distincts de quarantaine. Le témoin J313, sa variante ACPI et le profil recompilé à douze entrées atteignent le shell en émulation. Aucun démarrage physique du T6040 ni de Windows.

Le prototype ajoute la reconnaissance CPU, la sélection du décalage SMP et la définition UART. Le code Windows reste adapté au J313. Le prototype ne permet pas de lancer Windows sur le Mac. Aucun réglage de sécurité ou de démarrage modifié.

Les [problèmes à déboguer](README.md#à-déboguer) sont suivis séparément des [prochaines étapes](README.md#prochaines-étapes-techniques). La révision Mu épinglée dépend d’un commit MU_BASECORE indisponible. Une référence antérieure séparée permet de poursuivre l’étude. Voir [le bilan technique](audit/port.md), [les essais](TESTS.md) et [la suite](TODO.md).

## 23 décembre · propriétaire perdu après chargement de SP

En émulation, le [CPU 3 reprend la commande et son verrou](audit/lock-recovery.md) si le CPU 2 se fige après attribution de la pile mais avant sa validation finale. Le retour tardif du CPU 2 aboutit à WFE sans utilisation de cette pile. La perte permanente après validation finale reste ouverte.

## 23 décembre · suppression de l’arbitre fixe

Le CPU 0 peut terminer seul et trois secondaires peuvent se porter candidats. Le [test de triple panne](audit/arbiter.md) a rendu l’invite sur le CPU 3. Un CPU 2 retardé avant la réservation a perdu la course sans reprendre la pile. Les pauses de 2,1 s après la réservation et après le changement de pile ont laissé le CPU 2 propriétaire. Les [62 contrôles ciblés](TESTS.md#command-recovery) ont réussi. La version suivante couvre cette perte avant validation finale.

## 23 décembre · double panne pendant une commande

Les [cinq scénarios de reprise](TESTS.md#command-recovery) ont réussi avec Mu et m1n1 en émulation. Après le gel des CPU 0 et 1 au milieu du 102e lot, le CPU 2 a conservé les 101 lots validés, terminé le calcul et répondu à la commande suivante. Les CPU 3 à 11 ont progressé pendant la relève. Le [rapport](audit/command-recovery.md) distingue ce cas du défaut du seul minuteur du CPU 1 et décrit les limites de l’arbitrage.

## 23 décembre · relève du shell de Mu

La [sonde de relève](audit/shell-failover.md) rend la main au shell sur le CPU 1 si le CPU 0 ne publie plus de lots pendant deux secondes. Les CPU 2 à 11 continuent à calculer. Le témoin sans panne conserve la console sur le CPU 0. La reprise suppose un point de retour préparé et un remplaçant fonctionnel.

Pour les secondaires, le profil expérimental coupe CNTP avant la confirmation du retrait en EL2. Les fonctions de démarrage de m1n1 et les commandes privées de retrait restent liées au CPU 0. Aucun démarrage physique.

## 23 décembre · gel complet et défaillance du CPU 0 sans relève

Le [rapport de surveillance](audit/watch-primary.md) distingue les pannes de réarmement des gels où calcul et interruptions s’arrêtent ensemble. Mu a traité trois pannes successives. Dans un autre essai, le CPU 11 était toujours figé quand les CPU 2 et 5 ont cessé de réarmer leur minuteur. Tous deux se sont retirés avant le retour tardif du CPU 11. Les neuf CPU sains ont continué à progresser.

Les [60 contrôles ciblés](TESTS.md#watch-primary) ont réussi après relance. Deux arrêts pendant le démarrage PSCI ont conduit à séparer la limite hôte du minuteur interne d’Unicorn. Un contrôle supplémentaire vérifie l’arrêt sur délai et la réutilisation du moteur. La cause exacte des expirations reste à isoler. Les onze secondaires peuvent détecter une absence prolongée du primaire, puis constater son retour. Leurs calculs et leurs interruptions se poursuivent sans le CPU 0. Une panne persistante laisse la sonde sans retour au shell. Aucune reprise des fonctions UEFI par un secondaire ni validation sur matériel.

## 23 décembre · pannes simultanées et retour tardif

Le [rapport de charge](audit/timer-multi.md) couvre cinq scénarios en émulation. Avec trois pannes, les CPU 2 et 5 ont confirmé leur retrait avant l’expiration du délai du CPU 11. Celui-ci a rejoint l’attente EL2 environ deux secondes après l’expiration. Les neuf autres cœurs ont produit des résultats exacts et reçu des interruptions pendant toute la charge. Sans livraison du signal au CPU 11, Mu a conservé les deux retraits confirmés et signalé l’absence de la troisième confirmation. Dans un essai séparé, les onze secondaires se sont retirés et le primaire a terminé seul. Aucun cœur retiré n’est relancé.

## 23 décembre · perte ponctuelle et retrait d’un cœur en charge

Les [58 contrôles ciblés](TESTS.md#timer-watch) ont réussi. Le [modèle du minuteur](audit/timer-watch.md) réémet le signal après une perte isolée. Après arrêt du réarmement, Mu a fait retirer les CPU 11 et 2 dans deux essais distincts. Aucune interruption globale du calcul observée. Le CPU 5 est resté déclaré actif lorsque le banc a retenu son signal d’arrêt. L’IPI reste simulée et le retrait logique laisse la cible alimentée en attente EL2. La [campagne suivante](audit/timer-multi.md) étend la surveillance à plusieurs CPU.

## 23 décembre · démarrage PSCI et minuteurs en charge

Les onze CPU secondaires sont passés de `OFF` à `ON_PENDING` puis `ON` dans le même démarrage de Mu. Le [rapport par cœur](audit/psci-timer.md) recense 48 204 PPI 17 acquittés et douze résultats exacts en 181,00 s. Les 180 contrôles de progression sont positifs sur les douze CPU. Le shell reprend. En émulation, le CPU 0 utilise le pilote de Mu et chaque secondaire exécute une routine EL1 avec son propre vecteur. La charge est cadencée. Les [158 contrôles ciblés](TESTS.md#psci-timer) ont réussi séparément. Le routage AICv3 physique reste à valider.

## 23 décembre · minuteur et douze cœurs depuis hv_init

[125 contrôles ciblés](TESTS.md#hv-timer) réussis. Le [profil minuteur](audit/interrupts.md#hv-timer) atteint le shell de Mu, lit une commande par ConIn et réarme CNTP. Deux essais à douze cœurs confirment la présence simultanée de douze PPI 17 et du SPI 89 avant leur acquittement. Le CPU 0 exécute Mu. Les onze sondes secondaires démarrent dans un état préparé par le banc. Ces scénarios de simultanéité restent des témoins distincts du nouvel essai de charge.

Lors d’une répétition avec seuil fermé, les onze secondaires ont atteint la barrière sans le primaire. La préparation des moteurs précède désormais hv_start et une première barrière synchronise leur départ. La cause exacte de cet arrêt isolé reste à confirmer.

## 23 décembre · IRQ depuis hv_start sur une machine unique

[120 contrôles ciblés](TESTS.md#hv-irq) réussis. Une seule instance Unicorn exécute m1n1 et Mu. Dans les deux essais avec événement, le CPU 0 reçoit exactement une interruption. La sonde rétablit elle-même le seuil de priorité dans le cas différé. Le témoin sans événement expire. Les trois parcours reviennent au shell. Le [profil facultatif](audit/interrupts.md#hv-irq) suppose une plateforme préparée pour hv_start et une source AIC simulée. Ce témoin reste disponible avec son profil à un seul CPU.

## 23 décembre · réception du SPI 89 dans Mu

[82 contrôles ciblés](TESTS.md#aic-relay) ont réussi, dont neuf essais EL2 et deux démarrages de Mu pour le [relais intégré](audit/interrupts.md#mu-relay). La sonde EFI reçoit une interruption ou signale l’expiration attendue. Les deux essais reviennent au shell. Le profil de laboratoire utilise deux machines Unicorn, un GIC simulé et une unique route fictive. Ce profil à deux machines reste disponible comme témoin de régression.

## 23 décembre · rendez-vous mixte et relais logiciel

[123 scénarios ciblés](TESTS.md#rv-mixed) réussis. La charge mixte a duré 180,15 s avant l’injection des blocages. Le banc a contrôlé la progression des douze compteurs sur 172 intervalles, puis celle des neuf répondants. Les [trois absents](audit/rv-mixed.md) ont rejoint la quarantaine sans libération des pages. La détection reste pilotée par le banc. Le [test AICv3](audit/interrupts.md) couvre un relais simulé jusqu’à la tentative d’écriture du vGIC. Ce premier banc ne couvrait ni la ligne VI ni la réception par Mu.

## 23 décembre · expirations et retours désordonnés

Le [profil optionnel](audit/psci-inflight.md) a produit deux fois les mêmes images. [87 scénarios ciblés](TESTS.md#psci-inflight) ont réussi. L’annulation empêche la commande suivante. Trois cœurs absents en attente d’arrêt ont reçu leur FIQ après la quarantaine de Mu. Les douze moteurs ont atteint WFE. La quarantaine reste terminale. Le profil suivant étend cette expérience aux absents dans deux états différents.

## 23 décembre · appels PSCI simultanés et IPI retardées

Le [profil facultatif](audit/psci-parallel.md) corrige une réponse DENIED erronée pendant un démarrage concurrent. Deux constructions identiques, 81 contrôles ciblés réussis dont 17 nouveaux. Après le démarrage de Mu, dix moteurs émettent des SMC et le CPU 11 reçoit une FIQ après la quarantaine. Le banc observe les douze moteurs en attente. L’invité reste arrêté. La livraison des interruptions est simulée.

## 23 décembre · rendez-vous sur le binaire ARM64

Le [profil expérimental](audit/hv-rendezvous.md) a passé cinq démarrages de Mu, dont le refus de commutation avec le CPU 11 absent. Une autre variante, compilée deux fois à l’identique, a passé neuf essais directs EL2 et un démarrage de Mu suivi d’une quarantaine. Le primaire et dix secondaires rejoignent WFE. Le CPU 11 reste réservé. Le banc simule les IPI et les réponses initiales. Aucun essai de reprise après quarantaine. Les deux variantes restent facultatives.

## Firmware UEFI J313 compilé

La compilation Linux ARM64 lancée depuis le Terminal a abouti sur Mu 4ce521db. Stuart a vérifié 97 images. La copie locale de J313_EFI.fd correspond au SHA-256 du journal de compilation. Les trois tables brutes MADT, PPTT et GTDT du firmware concordent octet par octet avec les références isolées. Voir [le rapport](audit/acpi.md).

Ce résultat valide la fabrication du firmware M1 de repli et ses données ACPI. Le shell a ensuite été atteint dans Unicorn. L’adaptation du firmware au M4 Pro reste à réaliser.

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

Le diagnostic PE32+ AArch64 lit le profil ACPI J614sAP depuis une table système synthétique et distingue le J313. Le volume de diagnostic est reproductible. Le démarrage depuis m1n1 reste ouvert. Voir [les résultats](audit/efi-probe.md).

## Démarrage en VM ARM64

Trois essais QEMU supplémentaires passent sur le firmware générique EDK2. Le scénario à douze vCPU détecte huit écarts d’affinité avec le modèle J614sAP. Le firmware publie puis retire les copies OEM sans modifier les tables actives d’origine. La simulation ne couvre pas le démarrage de Mu pour le Mac. Les messages relatifs à des images UEFI, à ArmTrngLib et au TPM sont consignés dans [le rapport](audit/qemu.md).

## Conversion des affinités en VM

Les douze conversions aller-retour passent entre la MADT de QEMU et la table de laboratoire, y compris après sa publication comme OEM0. Le calcul du destinataire SPI retrouve les douze UID initiaux. Les tables actives du firmware et le pilote physique restent inchangés.

## Exécution sur les douze vCPU QEMU

Le banc PSCI indépendant d’UEFI a reçu douze réponses individuelles et détecté le dernier cœur manquant dans une VM à onze vCPU. La sonde UEFI confirme que GetRNG réussit malgré l’avertissement initial. Les protocoles TCG2 et MP Services sont absents sur la configuration testée. Voir [le rapport](audit/qemu.md).

## Réutilisation des tests et interruptions SGI

Les cinq exécutions des tests C des deux révisions m1n1 passent sur l’hôte. Les douze affinités de la MADT concordent avec les nœuds CPU Asahi sélectionnés à partir du relevé macOS. Les sept scénarios QEMU passent, soit 93 contrôles en tout. Le banc EL1 utilise le décodeur SGI de la branche hv/vgic-psci-robust. Il vérifie la livraison par vecteur IRQ, les priorités et la répétition d’une interruption active. Le chemin EL2 de m1n1 et le contrôleur AICv3 du Mac restent à valider. Voir [les choix de réutilisation](audit/interrupts.md).

## Mise à jour du 22 décembre · premier shell Mu en émulation

Le FD de repli J313 et sa variante ACPI J614s de laboratoire atteignent le shell et exécutent la sonde EFI sur un Cortex-A57 émulé. Le témoin à huit processeurs est distingué du profil à douze. La [mesure en mémoire](audit/mu-boot.md) complète les essais QEMU. PrePi conserve une limite de huit cœurs. ConIn, la couche EL2 et le matériel restent à valider. Aucun essai Windows.

## Profil J614sAP compilé depuis les sources

Le [profil de laboratoire](audit/mu-boot.md) transmet à DXE douze réservations de mémoire synthétiques au lieu de huit. Le contrôle vérifie directement les ressources HOB pour les nœuds cpu0 à cpu7 et cpu10 à cpu13. Les tables actives du FD recompilé correspondent aux références sans substitution en mémoire. Un seul cœur exécute Mu. La saisie ConIn et la fin du transfert m1n1 sont testées ci-dessous. Le démarrage physique du T6040 reste ouvert.

## Console série Mu · saisie confirmée en émulation

Le profil optionnel `--uart` corrige le retour de SerialPortWrite et préserve le masque IRQ. La reconstruction AArch64 a réussi et les empreintes des copies Linux et macOS concordent. Le [test interactif sous Unicorn](audit/mu-uart.md) a réussi trois fois de suite puis dans la suite complète. Sur un seul cœur émulé, le shell a lu la commande par UART, attendu Entrée et exécuté la sonde ACPI. Le clavier intégré et les interruptions physiques du M4 Pro restent à valider. Aucun essai Windows ni déploiement sur le Mac.

## Transfert assisté m1n1 → Mu

Le [banc de transfert](audit/mu-handoff.md) passe des dernières instructions de hv_start à Mu via hv_enter_guest et ERET sur un seul cœur émulé. Le shell charge la sonde EFI sur commande et revient à son invite. Les douze réservations et les tables ACPI sont contrôlées dans la même exécution. Le banc fournit encore les données initiales et la mémoire invitée. Le lancement complet de m1n1 et le paquet Mu propre au T6040 restent à réaliser.

## Traduction mémoire de second niveau

Dans un [scénario distinct](audit/mu-stage2.md), les tables construites par m1n1 sont actives pendant le transfert vers Mu et le test interactif. Le banc observe les accès à une page redirigée et le refus des accès hors plage. Il remplace encore l’allocateur de tables et la sortie de débogage de m1n1, puis retire ces deux interceptions avant le transfert. L’initialisation complète de l’hyperviseur, le traitement des fautes EL2 et les interruptions matérielles restent à valider.

## Exception de traduction et reprise du firmware

En émulation, Mu [reprend une lecture interrompue](audit/mu-retry.md) après restauration de la première page ADT par un gestionnaire de laboratoire. Le vecteur EL2 de m1n1 sauvegarde le contexte et ERET relance la même instruction. Le shell exécute ensuite la sonde ACPI et revient à son invite. Une écriture, un défaut de permission ou une seconde faute arrêtent le scénario. La variante Unicorn dédiée et les deux adaptations de la copie RAM de m1n1 limitent ce résultat au banc.

## Changement de traduction pendant PrePi

Le [huitième démarrage Mu](audit/mu-remap.md) redirige une page de paramètres déjà utilisée. Après invalidation du TLB, Mu lit la nouvelle base vidéo et revient au shell après la sonde ACPI. En retirant le TLBI dans une copie RAM de test, le même code lit l’ancienne valeur. Ce témoin s’arrête immédiatement après la lecture. Le scénario suivant reprend le traitement synchrone de m1n1. Le fonctionnement multicœur reste à vérifier.

## Traitement synchrone de m1n1

Le [neuvième démarrage de Mu](audit/mu-sync.md) passe par hv_exc_sync, le verrou global et hv_handle_dabort. La correction est insérée dans la copie RAM au niveau de l’appel au gestionnaire de faute. Le retour à la même instruction, le déverrouillage, la sonde ACPI et la seconde invite sont vérifiés en émulation. Sans correction, le refus de permission se répète. Avec la correction, il atteint le proxy de débogage dès le premier passage. La suite s’arrête à son entrée pour les refus. Le profil suivant traite les refus sans proxy.

## Arrêt autonome en EL2

Le [dixième démarrage Mu](audit/mu-stop.md) atteint le shell avec la correction compilée dans m1n1. Le code relocalisé reste intact. Lors d’un essai distinct, une lecture interdite dans PrePi déclenche la quarantaine dès la première faute. Le verrou est libre et le CPU reste hors de l’invité. Dans la première version du profil, un échec de publication de boot_args pouvait laisser la page absente.

## Restauration des traductions mémoire

Au [onzième démarrage Mu](audit/mu-stop.md#restauration-sous-verrou), la première publication ADT est refusée. m1n1 restaure la page des paramètres, vérifie les deux entrées et effectue une nouvelle tentative sous le même verrou. Mu rejoint le shell et exécute la sonde ACPI. En cas d’échec persistant ou de traduction inconnue, le vCPU reste en quarantaine. Deux compilations de cette version du profil donnent des images identiques. La cohérence entre cœurs reste à démontrer.

## Entrée de hv_start

Le [douzième démarrage de Mu](audit/mu-start.md) part de la première instruction de hv_start. m1n1 charge les arguments, publie deux pages de l’ADT hôte à 0x5300000000 et passe à Mu en EL1h. Le shell et la sonde ACPI fonctionnent après la reprise mémoire. Un essai séparé vérifie la lecture des deux pages depuis EL1. Le profil t6040-stop contrôle désormais la publication dans le code compilé. Une erreur de hv_map_hw ou une traduction incomplète entraîne la quarantaine avant ERET.

## Entrée de hv_init

Le [treizième démarrage de Mu](audit/mu-init.md) passe par hv_init, le chargement assisté et hv_start. m1n1 configure les tables, les files et les douze redistributeurs T6040, puis calcule les délais. Trois retours négatifs de hv_init bloquent le lancement. Le shell et la sonde ACPI fonctionnent sur un seul CPU émulé. La réponse SMP, deux lectures ID, l’accès au minuteur et les IRQ restent assistés. Le plan du vGIC 42 bits reste à raccorder à Mu.

## PSCI et démarrage des secondaires

Le [profil PSCI J614s](audit/mu-psci.md) valide le lien entre les nœuds de l’arbre matériel, les douze domaines CPU et les affinités du vGIC. Le banc surveille les réservations et les confirmations de CPU_ON. Dans un essai séparé du shell, les onze secondaires franchissent ERET à tour de rôle et vérifient leur argument en EL1h. Le gestionnaire SMC est appelé directement, le transport SMP est simulé dans ce premier test. Le lancement concurrent de Mu reste ouvert.

## Initialisation secondaire et attente SMP

Les [six essais de démarrage secondaire](audit/mu-secondary.md) exécutent le code compilé de publication, d’attente et d’initialisation. Les onze secondaires retrouvent à tour de rôle les paramètres de traduction, les huit registres de liste du vGIC et la cadence de 100 Hz du profil. Une réponse tardive permet la reprise. En son absence, le primaire attend et le masque invité reste inchangé pendant la fenêtre observée. Le banc simule la signalisation matérielle. Ce premier parcours invoque le gestionnaire directement.

## Du shell Mu au vecteur SMC de m1n1

Les [deux démarrages avec la sonde PSCI](audit/mu-smc.md) vérifient 21 puis 22 appels SMC. La sonde émet une seule demande de lancement du CPU 11. Elle observe soit une écriture en EL1h, soit quatre réponses ON_PENDING avant de rendre la main au shell avec EFI_TIMEOUT. Dans le second essai, le cœur tardif retrouve la page réservée après la sortie de la sonde. Trois blocages plus précoces interrompent le banc avant le retour de CPU_ON. Ces trois blocages restent reproductibles sur le profil témoin t6040-stop.

## Reprise dans m1n1 et lancements simultanés

Le [profil t6040-smp](audit/mu-smp-recovery.md) rend la main à Mu après cinq pannes, y compris pendant la préparation de la MMU. Toute cible annulée reste réservée et hors ligne. Le CPU 11 peut ensuite entrer en EL1h. Le gestionnaire compilé accepte cinq appels qui se chevauchent sur Unicorn. Le banc QEMU à douze vCPU vérifie cinq admissions concurrentes puis quatre avec une arrivée rejetée. Cette [étape de 249 contrôles](TESTS.md#smp-recovery) conserve le profil t6040-smp comme témoin.

## Délai ON_PENDING et cinq entrées sous Mu

Le [profil t6040-pending](audit/mu-pending.md) surveille la période entre la réception et l’admission. Avec les deux images complètes en émulation, les CPU 7 à 11 confirment chacun leur entrée en EL1h. Lors du second essai, le CPU 11 dépasse une seconde simulée et reste isolé après son retour tardif. Les [257 contrôles](TESTS.md#pending-mu) incluent les deux retours au shell. La préparation des secondaires reste séquentielle. Le banc synchronise une instruction atomique du masque invité. Ce témoin ne surveille que la phase précédant l’admission.

## Onze secondaires et CPU 0 actif

Avec [t6040-active](audit/mu-active.md), chacun des onze moteurs secondaires voit le compteur du CPU 0 avancer pendant le lancement. La sonde UEFI confirme onze écritures en EL1h. Sur les essais en panne, dix secondaires répondent et Mu retrouve le shell. Une expiration avant autorisation finale isole le CPU 11 en EL2. Après autorisation, Mu conserve sa page même si PSCI indique encore ON_PENDING. La reprise tardive et la confirmation entre deux lectures sont vérifiées. Les [270 contrôles](TESTS.md#active-mu) restent des essais hors matériel. Les IRQ, les caches et l’arrêt confirmé d’un cœur autorisé qui ne répond plus restent ouverts.

## 23 décembre · retrait et charge

Le profil [t6040-halt](audit/mu-halt.md) est compilé deux fois à l’identique. La cible confirme son retrait en EL2. Sans réponse, Mu retrouve le shell et conserve la page. Un rendez-vous obligatoire qui échoue atteint encore le diagnostic de panique. La [suite complète](TESTS.md#halt-mu) passe avec les pauses de 250 ms, y compris les scénarios admitted et race. Le contre-test détecte le blocage du CPU 11 alors que les onze autres progressent. La charge continue de 180,39 s a été mesurée séparément le 22 décembre.
