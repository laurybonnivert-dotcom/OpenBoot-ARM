# OpenBoot ARM

OpenBoot ARM vise à démarrer Windows 11 Pro ARM64 indépendamment de macOS sur un **MacBook Pro M4 Pro** (Mac16,8, profil J614sAP, puce T6040, 12 cœurs, 24 Gio).

**30 décembre 2026 · v0.2 en cours · [Windows PE ARM64](TESTS.md#winpe-quad-guide) · [Branche de référence](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/tree/develop)**

## Essai à huit CPU en cours

Windows PE a lancé ses sept CPU secondaires par PSCI sous m1n1 et Mu. Les huit minuteurs progressent. L’entrée dans `IoInitSystem` reste à confirmer. Ce profil de recherche n’active pas le clavier USB. La dernière console interactive vérifiée fonctionne à quatre CPU.

[Mesures à huit CPU](TESTS.md#winpe-octa) · [Reproduire](BUILD.md#winpe-octa-build) · [Routage et limites](audit/winpe-nt.md)

## 30 décembre · Six commandes à quatre CPU émulés

**Windows PE ARM64 répond encore après plus de deux minutes sans frappe.** Dans la même session sous m1n1 et Mu, le clavier USB virtuel a transmis 98 rapports. Le banc a vérifié six réponses, dont `cmd.exe` pour `dir /b cmd.exe`, et deux corrections par Retour arrière. Les quatre minuteurs ont avancé à chaque commande.

Le [diagnostic de sacdrv](audit/winpe-nt.md) montre que le pilote est présent et que la console de secours EMS est désactivée dans l’entrée de démarrage. Le retour `0xc000025e` persiste. Il n’empêche pas cette session de rejoindre l’invite.

[Résultats et première tentative interrompue](TESTS.md#winpe-quad-guide) · [Reproduction](BUILD.md#winpe-quad-build)

### Essai automatique à quatre CPU

**Windows PE ARM64 a exécuté trois commandes après `wpeinit`.** Dans le profil m1n1/Mu à quatre CPU, le banc a détecté l’invite 30 min 20 s après l’entrée dans le noyau. Il a vérifié chaque ligne avant Entrée, chaque réponse et le retour de l’invite. Les quatre minuteurs ont avancé pendant chaque commande.

| Commande USB | Réponse à l’écran |
|---|---|
| `ver` | `Microsoft Windows [Version 10.0.26100.1]` |
| `cd` | `X:\Windows\System32` |
| `echo test 6040` | `test 6040` |

Le CPU 2 a acquitté les 34 853 attentes d’interruption observées depuis l’entrée dans `IoInitSystem`. Le pilote `sacdrv` a de nouveau renvoyé `0xc000025e`. Les routines de démarrage des pilotes et d’initialisation des E/S ont terminé avec succès.

| Profil | Dernier point vérifié | Prochaine vérification |
|---|---|---|
| [Quatre CPU](TESTS.md#winpe-quad-guide) | Six réponses guidées après le test automatique | Tester le défilement et reproduire le délai de relâchement |
| [Deux CPU](TESTS.md#winpe-guide) | Six réponses en saisie guidée | Tester le défilement et la suspension du port |

Les moteurs partagent un fil hôte et s’exécutent à tour de rôle. Les essais utilisent le WIM d’origine en émulation. Aucun démarrage physique sur M4 Pro.

[Reproduire le test](BUILD.md#winpe-quad-build) · [Interpréter les mesures](audit/winpe-nt.md)

## 30 décembre · Clavier USB interactif sur deux CPU

**Windows PE a exécuté six commandes dans la même console, dont deux après correction avec Retour arrière.** La saisie a repris après 74 secondes d’attente. Le nouveau contrôle vérifie que les deux minuteurs avancent pendant chaque commande. Les 98 rapports clavier sont arrivés dans l’ordre prévu.

L’invite a été détectée 21 min 59 s après l’entrée dans le noyau. Le menu reste limité à quatre commandes et à six réponses sans défilement. Les moteurs avancent par alternance en émulation. Aucun démarrage physique.

[Mesures par commande](TESTS.md#winpe-guide) · [Reproduire le test](BUILD.md#winpe-pair)

## 29 décembre · Windows PE répond au clavier USB avec deux CPU émulés

**Les deux CPU sont restés actifs jusqu’à l’invite et pendant trois commandes.** Avec m1n1, Mu 42 bits et le WIM ARM64 d’origine, Windows a lancé le CPU 1 par PSCI. L’invite est apparue après `wpeinit`, 23 min 43 s après l’entrée dans le noyau. Le banc a vérifié chaque ligne avant Entrée, chaque réponse et le retour de l’invite.

| Commande au clavier USB émulé | Réponse à l’écran |
|---|---|
| `ver` | `Microsoft Windows [Version 10.0.26100.1]` |
| `cd` | `X:\Windows\System32` |
| `echo test 6040` | `test 6040` |

Les [mesures de cet essai](TESTS.md#winpe-dual-run) couvrent 44 rapports clavier et 83 interruptions USB. Les deux moteurs partagent la RAM invitée et avancent à tour de rôle sur un fil hôte. Aucun démarrage physique sur M4 Pro.

[Reproduire le test](BUILD.md#winpe-pair) · [Détails et limites](audit/winpe-nt.md)

## 29 décembre · Clavier USB interactif sous m1n1 et Mu

Sur un seul CPU avec le WIM d’origine, le [mode interactif](BUILD.md#mu-hid) permet de choisir jusqu’à six commandes dans une même session. Cinq commandes ont rendu la main, dont une après correction avec Retour arrière. Le terminal propose `cd`, `ver`, `dir /b cmd.exe` et `echo test 6040`. La commande locale `:corriger` saisit `vev`, efface le dernier caractère et complète `ver`. Le test compare les pixels avant Entrée puis contrôle chaque réponse et le retour de l’invite.

[Résultats USB](TESTS.md#mu-hid) · [Diagnostic](audit/mu-hid.md)

## 29 décembre · Trois commandes Windows PE au clavier USB sous m1n1 et Mu

**Mu détecte le clavier virtuel, lit ses descripteurs USB et HID et reçoit la touche V puis son relâchement.** Une application UEFI vérifie les deux rapports de huit octets et le retour au shell.

**Windows PE ARM64 a exécuté trois commandes dans la même session avec le WIM d’origine.** Le profil `--usb` passe par XHC1, m1n1 et Mu. Le banc a vérifié à l’écran chaque ligne avant Entrée, chaque réponse et le retour de l’invite.

| Commande | Réponse observée |
|---|---|
| `ver` | `Microsoft Windows [Version 10.0.26100.1]` |
| `cd` | `X:\Windows\System32` |
| `echo test 6040` | `test 6040` |

Les 44 rapports clavier ont été reçus dans l’ordre et les 93 interruptions USB acquittées. Ce scénario automatique utilise un seul CPU émulé. Aucun essai physique sur Mac.

[Résultats USB](TESTS.md#mu-hid) · [Reproduire les essais](BUILD.md#mu-hid) · [Diagnostic](audit/mu-hid.md)

## 29 décembre · Première interruption USB dans m1n1 et Mu

**Mu a envoyé une commande de test au contrôleur xHCI émulé et reçu sa réponse sur la ligne 857.** Le test vérifie l’événement en mémoire puis le retour au shell UEFI. L’interruption arrive une fois en mode normal et après un retard imposé. Elle reste silencieuse quand Mu la masque.

[Résultats](TESTS.md#mu-xhci) · [Test reproductible](BUILD.md#mu-xhci) · [Fonctionnement et limites](audit/mu-xhci.md)

## 29 décembre · Clavier USB virtuel sous Windows PE

**Six commandes vérifiées dans la même session avec le WIM d’origine.** Sur le banc indépendant QEMU virt/EDK2, Windows a répondu deux fois à chacune des commandes `cd`, `echo test 6040` et `ver`. Un autre démarrage a vérifié la correction de `vev` par Retour arrière avant validation de `ver`. Le test compare les pixels de chaque saisie, de chaque réponse et de la nouvelle invite.

[Rejouer le test USB](BUILD.md#clavier-usb-virtuel-sous-qemu) · [Résultats](TESTS.md#winpe-hid) · [Limites et références](audit/winpe-hid.md)

Ces commandes ont été saisies sur le banc générique QEMU. Aucun essai physique sur Mac.

## 29 décembre · Console instrumentée sous m1n1/Mu

**16 commandes et 48 lignes de réponse vérifiées dans la même console Windows PE ARM64 en émulation.** La fenêtre a défilé de 56 lignes. Le terminal a accepté deux commandes supplémentaires saisies après les 14 premières. La dernière, `echo openboot 16`, a affiché `openboot 16` et rendu la main.

| Commande | Résultat observé |
|---|---|
| `ver` | `Microsoft Windows [Version 10.0.26100.1]` |
| `cd` | `X:\Windows\System32` |
| `dir /b cmd.exe` | `cmd.exe` |
| `dir /b win*.exe` | `wininit.exe`, `winlogon.exe` et `winpeshl.exe` |
| `dir /b wp*.exe` | `wpeinit.exe`, `wpeutil.exe` et `wpr.exe` |
| `dir /b w*.exe` | 13 fichiers vérifiés deux fois |

Les 292 mises en veille ont toutes été suivies d’une reprise. La session s’est terminée avec le code 0. Le WIM d’origine conserve son empreinte. [Résultats et limites](audit/winpe-nt.md) · [Démarrer le terminal](BUILD.md#saisir-plusieurs-commandes-winpe) · [Rejouer les 16 commandes](tests/winpe_scroll.txt).

**À tester dans la console Mu** — une attente prolongée, l’interruption d’une ligne et les sorties qui occupent plusieurs écrans. La sonde accepte une liste limitée de commandes en mode texte. La voie USB reste à raccorder à ce profil.

Le banc NT de référence active uniquement le premier CPU et déclare XHC1 absent. Aucun essai physique ni installation.

## 24 décembre · [Essais sous charge](TESTS.md#psci-gic)

**Les 12 cœurs émulés ont calculé ensemble pendant 60,43 secondes.** Depuis Mu, les onze secondaires démarrent par PSCI. Leurs minuteurs et celui du primaire restent actifs pendant les 30 paires d’envois simultanés. Les 60 SGI sont acquittées par le CPU 11. Le CPU 3 modifie les priorités et les masques de cette cible sans arrêter son minuteur. Mu revient au shell UEFI. [Détail des mesures](audit/psci-gic.md).

## 24 décembre · [Pilote GICv3 et premières SGI](TESTS.md#gicv3-sgi)

**Mu sélectionne son pilote GICv3 en émulation.** Le primaire acquitte le minuteur et l’interruption partagée par les registres système. Les cinq nouveaux démarrages retrouvent le shell UEFI sans accès à l’ancienne interface GICC.

**La sonde EFI envoie des interruptions logicielles aux 11 secondaires et au primaire.** Les essais vérifient les destinataires, l’ordre des priorités et les écritures locales dans les douze redistributeurs. Deux demandes identiques en attente donnent une seule livraison par cible. [Mesures et limites du profil GICv3](audit/gicv3-sgi.md).

## 24 décembre · [Synchronisation par IPI et premiers essais ICC](TESTS.md#ipi-icc)

**m1n1 peut interrompre les 11 cœurs secondaires en émulation.** Le primaire a enchaîné 64 changements de page sans attendre de réponse du code invité. Les 704 IPI ont été acquittées et les 12 cœurs ont exécuté 768 invalidations locales au total. Quand une IPI est perdue, m1n1 conserve l’ancienne page et bloque la reprise collective.

**Les 11 secondaires acquittent leur minuteur via les registres système GICv3.** Dans cet essai séparé, la sonde EFI de Mu désactive puis réactive le groupe 1 sur le primaire. Les deux interruptions en attente sont conservées. Mu retrouve le shell dans les trois scénarios. [Résultats, limites et procédure](audit/ipi-icc.md).

## 24 décembre · [Premier distributeur et mémoire partagée](TESTS.md#memory-vgic)

**Mu pilote désormais le distributeur d’interruptions en émulation.** Dans deux essais à douze cœurs, les douze interruptions de minuteur et une interruption partagée étaient en attente ensemble. Chacune a été acquittée une fois. Le shell est revenu aussi quand la source partagée était absente, après le délai prévu.

Dans un essai mémoire séparé, les douze cœurs ont partagé successivement deux pages physiques derrière la même adresse. Sur 16 changements, m1n1 a attendu les 12 confirmations avant chaque retrait et chaque publication. Le [banc et ses limites](audit/memory-vgic.md) détaillent les 192 invalidations et les 2 448 lectures.

## 23 décembre · [Reprise sous verrou après attribution de la pile](TESTS.md#command-recovery)

**Le CPU 3 a repris la commande UEFI `sum 256` en 7,827 s en émulation.** Après la panne des CPU 0 et 1, le CPU 2 s’est arrêté définitivement juste après avoir restauré son pointeur de pile. Les CPU 4 à 11 ont continué à calculer et à recevoir leurs interruptions. Le CPU 4 a pu lire le résultat exact après libération du verrou.

La [reprise sous verrou](audit/lock-recovery.md) reste possible tant que la pile restaurée n’a pas été utilisée. La commande gère son propre verrou. Une panne après validation finale ou dans un service UEFI qui conserve un verrou reste à traiter. Aucun essai physique.

## Étape précédente sans arbitre permanent

**Le CPU 3 a terminé la commande UEFI après le gel simultané des CPU 0, 1 et 2 en émulation.** L’invite de Mu est revenue en 5,690 s. Les huit autres cœurs ont continué à calculer et à recevoir leurs interruptions. Si seul le CPU 2 se fige, le CPU 0 peut maintenant terminer le calcul seul.

La [réservation atomique de la pile](audit/arbiter.md) empêche un candidat retardé de reprendre la console déjà attribuée. Dans cette version, une panne définitive après réservation bloquait encore le shell.

## Première version avec arbitre fixe

**En émulation, le CPU 2 a terminé la commande `sum 256` après le gel simultané du CPU 0 et de son remplaçant, le CPU 1.** Le shell de Mu a rendu l’invite en 3,841 s. Les neuf autres cœurs ont continué à calculer et à recevoir leurs interruptions. Après le retour des deux CPU, la console est restée sur le CPU 2.

La [commande de laboratoire](audit/command-recovery.md) conserve les lots terminés et recalcule le lot interrompu. Cette première version exigeait un CPU 2 disponible.

## Relève du shell hors commande

**Le CPU 1 a repris le shell de Mu pendant un gel du CPU 0 en émulation.** La première invite est apparue après 2,385 s de gel. Les dix autres cœurs ont continué à calculer et à recevoir leurs interruptions. Après le retour tardif du CPU 0, le CPU 1 a répondu à une deuxième commande. Cette [relève automatique](audit/shell-failover.md) fonctionne à un point de retour préparé dans la sonde EFI. Le CPU de démarrage de m1n1 reste inchangé.

Sur le nouveau profil, m1n1 coupe aussi le minuteur de chaque secondaire qui revient en EL2 pour confirmer son retrait. Un cœur encore figé reste ON et conserve sa page.

## Essais antérieurs sans relève

**Les onze secondaires poursuivent leur calcul quand le CPU 0 se bloque en émulation.** Chaque secondaire surveille la progression du primaire depuis son propre gestionnaire de minuteur. Après cinq secondes de gel, tous ont constaté sa reprise et Mu a retrouvé le shell. Pendant un gel maintenu 18,102 s, les onze secondaires ont publié des lots représentant 162 316 288 itérations et acquitté 3 862 interruptions de minuteur. Avec cette première sonde sans relève, le shell reste indisponible pendant le gel. Le [diagnostic du banc](audit/watch-primary.md#limites-et-diagnostic) suit aussi deux interruptions de démarrage avant la charge. [Mesures et limites](audit/watch-primary.md).

Mu distingue aussi le défaut de réarmement d’un secondaire encore actif du gel conjoint de son calcul et de son minuteur. Les retraits successifs des CPU 11, 2 et 5 ont été confirmés. Un cœur figé reste déclaré ON tant que son retrait en EL2 n’est pas confirmé.

**Pannes simultanées des minuteurs secondaires.** Pendant la charge en émulation, les CPU 2, 5 et 11 ont cessé de réarmer leur minuteur. Mu a obtenu le retrait des CPU 2 et 5, puis celui du CPU 11 après expiration de son délai. Les neuf cœurs sains ont continué à calculer et à recevoir leurs interruptions. [Résultats et limites](audit/timer-multi.md).

Le retour tardif se fait en EL2 pour terminer le retrait. Le cœur rejoint l’attente WFE et reste hors de l’invité. Le banc conserve sa page et sa pile.

Une perte isolée du signal est récupérée à la même échéance, sans retrait. Si le signal d’arrêt ne parvient pas à la cible, Mu signale un délai dépassé et conserve sa page réservée.

**Mu a démarré les onze cœurs secondaires via PSCI, puis les douze cœurs ont calculé sous interruptions périodiques.** Le [test de charge en émulation](audit/psci-timer.md) a enregistré 48 204 interruptions de minuteur et 3 329 748 992 itérations. Les douze calculs sont exacts. Sur 180 intervalles, chaque cœur a progressé et reçu des interruptions. Mu est revenu au shell UEFI.

Les onze appels `CPU_ON` se succèdent. Les entrées secondaires se font en parallèle dans une routine EL1 de la sonde EFI. Le primaire reste dans Mu. Le banc espace les tranches des secondaires de 250 ms pour limiter la charge du Mac.

Le prototype atteint le **shell UEFI en émulation depuis [hv_init](audit/mu-init.md)**. m1n1 initialise la traduction mémoire, les domaines de gestion des cœurs (PSCI), le contrôleur d’interruptions virtuel (vGIC) et les délais du minuteur. Le banc prépare ensuite la mémoire de Mu. `hv_start` vérifie la publication de l’arbre matériel hôte avant le passage en EL1. Mu reprend après la faute mémoire injectée, exécute la sonde ACPI et revient au shell.

Le banc utilise un firmware de laboratoire dérivé du M1 J313 avec un moteur Unicorn par cœur dans les essais parallèles. Au-delà de quatre CPU, la console de WinPE reste à vérifier. Windows 11 complet et le démarrage physique sur M4 Pro restent à démontrer. Aucun installeur n’est disponible.

[État détaillé](STATUS.md) · [Plan par version](ROADMAP.md) · [Tâches ouvertes](TODO.md) · [Compatibilité](COMPATIBILITY.md) · [Tests](TESTS.md) · [Journal](CHANGELOG.md)

**Essai antérieur sans minuteurs périodiques, pendant 180,39 secondes.** Après le [démarrage parallèle des onze secondaires](audit/mu-active.md), le CPU 0 reste actif dans Mu. Les douze compteurs avancent sur les 168 intervalles mesurés et les douze résultats sont exacts. Le shell reprend après la charge.

Le [profil t6040-halt](audit/mu-halt.md) permet à Mu de demander l’arrêt d’un secondaire déjà autorisé. Seul le cœur visé peut confirmer son retrait en EL2. S’il ne revient pas, Mu signale l’absence de confirmation. Sa page et sa pile restent réservées dans tous les cas.

**Trois blocages après 180,15 secondes de calcul.** Le [banc de charge](audit/rv-mixed.md) a suspendu les CPU 9, 10 et 11 alors que les neuf autres progressaient. Seuls les CPU 9 et 11 avaient ensuite une demande d’arrêt. m1n1 a isolé l’invité et conservé les douze pages pendant les retours tardifs. Cette quarantaine est terminale.

**Douze interruptions de minuteur et un SPI en attente ensemble.** Depuis `hv_init`, m1n1 transmet le [minuteur au vGIC](audit/interrupts.md#hv-timer). Chaque cœur émulé acquitte une fois son interruption locale. Le CPU 0 traite aussi le SPI 89. Le résultat est identique après fermeture puis réouverture du masque de priorité par Mu. Le CPU 0 exécute Mu, les onze secondaires déjà admis exécutent une sonde EL1 minimale.

**La console UEFI fonctionne avec ce minuteur.** Mu a lu une commande sur l’UART émulé, exécuté la sonde ACPI et retrouvé le shell. Le banc limite le nombre d’échéances. Le processeur émulé prend les interruptions sans passage manuel au gestionnaire.

## État actuel

| Composant | Résultat observé | Limite actuelle |
|---|---|---|
| [Média Windows PE ARM64](audit/winpe.md) | Entrée de `BOOTAA64.EFI`, lecture du média GPT et transfert au noyau vérifiés. | [Trois commandes sur quatre CPU](TESTS.md#winpe-quad-usb) et [saisie guidée sur deux CPU](TESTS.md#winpe-guide). |
| [m1n1](audit/port.md) | Deux compilations du prototype T6040 donnent les mêmes images. Le prototype reconnaît les CPU et définit les paramètres SMP et UART. | Le banc simule la réponse SMP et les périphériques Apple. |
| [PSCI du T6040](audit/mu-psci.md) | m1n1 traite [cinq blocages avant réception](audit/mu-smp-recovery.md), [l’attente avant admission](audit/mu-pending.md) et le délai entre admission et autorisation finale. | Les onze appels CPU_ON et la préparation SMP sont successifs. Les entrées s’exécutent en parallèle. Le dernier essai utilise le compteur émulé pour les délais PSCI. Les signaux interprocesseurs restent simulés. |
| [Transfert vers Mu](audit/mu-start.md) | Le profil compilé vérifie le retour de `hv_map_hw` et les deux pages de l’arbre hôte. Toute erreur contrôlée bloque l’entrée dans Mu. | Une publication partielle entraîne la quarantaine du CPU. Les pages déjà publiées peuvent rester accessibles dans les tables. |
| [Mémoire et exceptions EL2](audit/mu-sync.md) | Avec les [tables de second niveau](audit/mu-stage2.md) actives, `hv_exc_sync` et `hv_handle_dabort` exécutent la [reprise de la lecture ADT](audit/mu-retry.md). Le verrou est libéré avant ERET. | La réparation est limitée à une lecture. Le banc simule des registres EL2 et présente à Mu un identifiant Cortex-A57. |
| [Arrêt sur refus](audit/mu-stop.md) | Le CPU quitte le masque invité et les deux voies de retour restent bloquées. Une double panne ou une restauration incomplète entraîne la quarantaine. | Le banc active explicitement cette fonction. |
| [Restauration et reprise](audit/mu-stop.md#restauration-sous-verrou) | Après une erreur de pagination, m1n1 rétablit les entrées ADT et `boot_args` sous verrou. Le mode 2 autorise une seule nouvelle tentative. | Le défaut est injecté. Le test suppose des tables préparées et un seul CPU. |
| [Changement de page à chaud](audit/mu-remap.md) | Après invalidation du cache de traduction (TLB), Mu relit ses paramètres sur la nouvelle page. Sans invalidation, le témoin lit l’ancienne adresse vidéo. | Le [rendez-vous par IPI](audit/ipi-icc.md) reste à tester pendant une commande de Mu. |
| [Mu et ACPI](audit/mu-boot.md) | Le profil recompilé réserve douze zones mémoire. La [sonde EFI](audit/efi-probe.md) vérifie les douze entrées CPU et la [console série](audit/mu-uart.md) accepte les commandes. | Le nouveau profil utilise un minuteur émulé à durée bornée. Le firmware propre au T6040 reste à construire. |
| [Multicœur et interruptions](audit/interrupts.md) | Un [test QEMU séparé](audit/qemu.md) obtient douze réponses et détecte un cœur manquant, une erreur de routage et une inversion de priorité. | Les douze moteurs partagent la RAM du banc Mu. L’instruction LDSETAL est synchronisée par le banc. Le routage AICv3 et le retrait d’un cœur pendant une IRQ restent à valider. |

**23 décembre · [Rendez-vous EL2 avec Mu complet](audit/hv-rendezvous.md).** Si le CPU 11 reste muet, m1n1 peut refuser la commutation du débogueur après une relance. Mu retrouve alors le shell. Pour un rendez-vous obligatoire, une seconde variante expérimentale place les onze répondants en attente et garde les ressources du CPU absent réservées. Cette quarantaine arrête l’invité. Les deux options restent désactivées par défaut.

**23 décembre · [PSCI simultané et interruptions retardées](audit/psci-parallel.md).** Dans la variante expérimentale, deux appels CPU_ON concurrents sur la même cible réservent une seule fois son contexte. Dix appels SMC simultanés ont reçu les réponses attendues après le démarrage de Mu. À la réception tardive d’une commande annulée, le secondaire rejoint WFE sans exécuter la commande.

**23 décembre · [Commandes SMP en cours](audit/psci-inflight.md).** Le nouveau profil bloque la suite d’un lancement après expiration, même si le secondaire avait commencé son initialisation. Avec Mu en émulation, les CPU 9, 10 et 11 ont manqué le rendez-vous puis rejoint l’attente dans l’ordre inverse des relances. Les trois pages et les contextes sont restés intacts.

## Plan d’avancement

Les essais des versions 0.3 à 0.5 avancent en parallèle. Chaque jalon reste ouvert jusqu’à validation de son critère sur le profil visé.

| Version | État | Critère de passage |
|---|---|---|
| 0.1 | Réalisé | Environnement initial et archive historique séparée. |
| 0.2 | En cours | Finaliser l’audit et reproduire les compilations de référence avec les dépendances épinglées. |
| 0.3 | Partiel | Valider ensemble la topologie T6040, la mémoire et le routage des interruptions dans m1n1. |
| 0.4 | Partiel | Construire deux fois le firmware UEFI cible dans des environnements propres et comparer les images. |
| 0.5 | Partiel | Atteindre le shell du profil T6040 en simulation depuis l’initialisation de m1n1. |
| 0.6 | Validé en émulation | Invite WinPE ARM64, seize commandes sur un CPU, six commandes USB sur deux CPU et trois sur quatre CPU. |
| 0.7 | À faire | Démarrer Windows 11 Pro ARM64. |
| 0.8 | À faire | Intégrer les pilotes de stockage, d’entrée et de réseau. |
| 0.9 | À faire | Activer et tester l’accélération graphique. |
| 1.0 | À faire | Proposer un assistant graphique d’installation. |

## À déboguer

| Problème observé | Conséquence | Vérification attendue |
|---|---|---|
| [Deux CPU sous WinPE](audit/winpe-nt.md) | Le contrôle d’écran suppose une fenêtre fixe. | Vérifier le défilement avant d’allonger les sessions et tester les lectures USB pendant la suspension du port. |
| [Disque WinPE](audit/winpe.md) | Le volume FAT32 sans GPT renvoie `EFI_INVALID_PARAMETER`. Le disque GPT atteint le noyau. | Tester des sorties de plusieurs écrans dans la [console invitée](audit/winpe-nt.md) et les attentes prolongées sous NT. Suivre la PPI de Mu si `HCR_EL2` varie. |
| [Plages du vGIC](audit/mu-init.md) | Le [profil combiné](audit/psci-gic.md) couvre les priorités et les masques SGI à distance sur une cible active. | Tester deux écrivains sur le même mot, le sommeil et le routage du SPI. |
| [Relève du shell](audit/lock-recovery.md) | Le CPU 3 peut récupérer une pile réservée et reprendre le verrou privé de la commande. Les commandes de retrait restent liées au CPU 0. | Traiter la perte après validation finale et les verrous détenus par des services de Mu. |
| [Cœur sans retour en EL2](audit/hv-rendezvous.md) | Le profil mixte accepte des CPU actifs si au moins un absent attend son arrêt. Les autres cas restent en échec. | Faire détecter le blocage par Mu et vérifier les transitions pendant le rendez-vous. |
| [Registres de hv_init](audit/mu-init.md) | Le profil minuteur règle CNTHCTL_EL2 dans m1n1. La lecture ID_AA64MMFR0_EL1 de PrePi reste assistée dans le profil GICv3. | Traiter cette lecture dans m1n1 et vérifier le partage du minuteur avec la surveillance EL2. |
| [Échec de la restauration](audit/mu-stop.md) | Si m1n1 ne peut pas rétablir la page initiale, les paramètres peuvent rester absents ou redirigés. L’invité reste arrêté. | Vérifier que tous les cœurs quittent l’invité avant toute réutilisation des pages. |
| [Dépendance Mu indisponible](audit/port.md) | Mu `4ffc4744` demande MU_BASECORE `636ae5d4`, introuvable lors du dernier contrôle. Les essais utilisent Mu `4ce521db`, antérieur à ANS-DIRECT. | Retrouver la révision exacte et reproduire la compilation ANS-DIRECT séparément du témoin J313. |
| [Indexation des CPU](audit/topology.md) | Les identifiants matériels passent de 7 à 10. L’indexation directe produit quatre erreurs sur douze. Une affinité inconnue peut être confondue avec le cœur 0. | La conversion est intégrée pour GICR_TYPER. Vérifier les MPIDR réels et le routage inverse. |
| [Journal des traductions](audit/mu-stage2.md) | Le champ `pa` conserve les bits d’attributs `0x7fc`. La traduction exécutée par le processeur émulé est correcte. | Vérifier les lecteurs du journal pour qu’ils distinguent l’adresse physique des attributs. |

## Prochaines étapes techniques

Pour [Windows PE](audit/mu-hid.md), tester les touches maintenues, le défilement de la console et le réveil du port USB avec des lectures en attente.

1. **Tester les pannes pendant la charge.** Injecter la panne au moment où la sonde publie un lot, puis après la validation finale de la pile. Vérifier comment isoler un propriétaire qui a déjà commencé à modifier des données partagées. Vérifier la reprise après plusieurs gels, puis le retour après la fin de la sonde. Déclencher les SMC concurrents depuis la sonde EFI pendant la charge et vérifier les délais avec un minuteur indépendant côté invité.
2. **Étendre le test mémoire.** Isoler la cause de [l’expiration au 14ᵉ changement](TESTS.md#ipi-icc) et mesurer les délais avec un compteur indépendant. Tester sous Mu avec la MMU active et traiter la panne du coordinateur.
3. **Étendre la livraison autonome.** Étendre la [charge PSCI et SGI](audit/psci-gic.md) à plusieurs cibles simultanées. Tester un réarmement tardif à la limite du délai. Ajouter le SPI 89 à la charge, saturer les registres de liste et retirer une cible pendant une livraison.
4. **Préparer le profil T6040.** Vérifier les réservations mémoire et les tables ACPI, puis reproduire la construction du firmware. Commencer les essais de stockage sur disque virtuel avant de poursuivre les travaux [PCIe](audit/pcie.md) et [DART/SART](audit/iommu.md).

## Reproduire les contrôles

La [procédure de charge à douze cœurs](BUILD.md#multi-build) nécessite les images du laboratoire. Pour les neuf tests locaux hors ligne, lancer depuis la racine du dépôt la commande suivante.

```sh
sh scripts/test.sh
```

La [dernière suite complète](TESTS.md#halt-mu) compte **244 tests unitaires ou d’intégration, 9 scénarios QEMU, 28 démarrages de Mu et un essai de blocage en cours de calcul**. Pour la reproduire, préparer les images avec [BUILD.md](BUILD.md), reconstruire la variante Unicorn avec `sh scripts/build-emulator.sh --el2`, puis suivre la [procédure du profil compilé](TESTS.md#halt-mu) avec `OB_MU_RETRY=1`, `OB_MU_STOP`, `OB_MU_SMP`, `OB_MU_PENDING`, `OB_MU_ACTIVE`, `OB_MU_HALT` et `OB_QEMU=1`. Les chemins de compilation sont propres au banc. Les images et journaux de VM sont exclus de Git.

## Références et suivi

- [Matériel](HARDWARE.md) · [Vérifications locales](audit/local.md) · [Windows et dépendances](audit/windows.md) · [Lignées de m1n1](audit/m1n1.md) · [Firmware et pilotes NT](audit/nt.md) · [Autres projets](audit/others.md) · [Licences](LICENSES.md)
- Les sources du projet se trouvent dans [port](port/) et [scripts](scripts/). Les [analyses](audit/) précisent les révisions, les conditions d’essai et leurs limites.
- `develop` rassemble les étapes testées. `main` conserve les jalons validés avec Laury. Les [consignes du projet](AGENTS.md) encadrent les fusions et les essais matériels.
