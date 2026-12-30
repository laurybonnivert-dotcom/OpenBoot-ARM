# Tests d’OpenBoot ARM

<a name="winpe-octa"></a>

## 30 décembre · Démarrage partiel de Windows PE à huit CPU

[Reproduction](BUILD.md#winpe-octa-build) · [Choix du modèle](audit/winpe-nt.md)

Les essais sans média ont vérifié trois relevés en hausse pour huit compteurs dans la même page, avec des appels depuis EL1t et EL1h. L’ordre synthétique des admissions est 4, 1, 7, 3, 6, 2, 5. Dans le profil de test USB, le CPU 4 règle la priorité et le masque du SPI 857. Ce test n’exécute aucun pilote Windows.

Avec le WIM ARM64 et XHC1 absent, Windows a demandé les CPU 1 à 7 dans l’ordre. Le banc a vérifié les sept entrées par PSCI et le retour de `KeStartAllProcessors`.

| Essai | Avancement confirmé | Limite |
|---|---|---|
| Tranches de 2,2 ms | Processus Registry à 89,6 s et retour de `MiZeroPageCalibrate` | Expiration à 600 s avant `IoInitSystem` |
| Tranches de 1,1 ms à huit moteurs | Retour de `KeStartAllProcessors` à 56,0 s et processus Registry à 218,2 s | Connexion perdue après plus de 600 s. Sortie inconnue |

Au dernier relevé du premier essai, les huit compteurs de PPI 18 vont de 151 362 à 273 125. Le compteur de pertes IPI est nul sur les huit moteurs. Le pic résident est de 2 484 Mio. Ces mesures confirment l’activité des CPU sans démontrer la fin de la phase 1. Le second essai conserve des compteurs actifs. Aucune conclusion sur un gain de vitesse. Aucun résultat de console à huit CPU.

<a name="winpe-quad-guide"></a>

## 30 décembre · Saisie guidée prolongée à quatre CPU

[Reproduction](BUILD.md#winpe-quad-build) · [Clavier](audit/mu-hid.md) · [Diagnostic de sacdrv](audit/winpe-nt.md)

La première tentative a affiché `diir /b cmmd.exe` après 46 rapports HID. Entrée est restée bloquée. Arrêt volontaire du banc avec le code 130. La capture relue hors ligne confirme 16 caractères au lieu de 14.

Après correction, `--quad --usb-interactive` se termine avec le code 0. Deux observations de l’invite à 1 785,8 s depuis NT. Une ligne hors menu a été refusée avant la première frappe. Les pauses de 139,4 s et 61,5 s précèdent les commandes 2 et 4. Les compteurs ci-dessous excluent ces pauses.

| Commande | Réponse | CPU 0 | CPU 1 | CPU 2 | CPU 3 | Rapports HID |
|---|---|---:|---:|---:|---:|---:|
| `vev` corrigé en `ver` | Windows 10.0.26100.1 | 675 | 457 | 303 | 489 | 12 |
| `cd` | `X:\Windows\System32` | 279 | 182 | 254 | 180 | 6 |
| `dir /b cmd.exe` | `cmd.exe` | 882 | 608 | 756 | 301 | 30 |
| `echo test 6040` | `test 6040` | 753 | 587 | 488 | 331 | 30 |
| `ver` | Windows 10.0.26100.1 | 419 | 326 | 287 | 65 | 8 |
| `vev` corrigé en `ver` | Windows 10.0.26100.1 | 461 | 275 | 422 | 122 | 12 |

Le banc a vérifié l’historique à l’écran et la dernière invite. Aucun effacement de doublon nécessaire pendant cette exécution. Total de 138 SPI 857 acquittés, dont 98 pour les frappes. Le CPU 2 a acquitté les 32 452 attentes IPI échantillonnées, avec un maximum observé de 14,85 ms. Aucun bit restant à l’arrêt. Le primaire a repris les 43 781 WFI et les 1 093 accès MMIO. Pic résident de 2 737 Mio. Empreintes du BCD EFI et de `boot.wim` inchangées.

Sur 71 retours du chargeur de pilotes intégrés, seul celui de `sacdrv` est non nul, à 144,1 s depuis NT. SPCR absente de la XSDT active. Le stockage, le passage en EL0 et l’invite ont ensuite été vérifiés. Les trois retours de `IopInitializeBootDrivers`, `IopInitializeSystemDrivers` et `IoInitSystem` valent zéro.

### Témoin court sans XHC1

Deux essais de `--quad --drivers` se sont arrêtés pendant le dernier WFI du primaire, le second après une seule reprise du moteur. Après correction, la sonde a relevé `sacdrv` à 139,9 s depuis NT puis le dixième retour nul. Les 513 attentes du primaire et les 1 093 accès MMIO ont tous repris. Code de sortie 0. Le contrôle s’arrête avant la fin des pilotes. Les régressions hors média ont validé 124 tests Python, les contrôles C, les deux modes de pile PSCI et le clavier Mu.

<a name="winpe-quad-usb"></a>

## 30 décembre · Pilotes, IPI et clavier sur quatre CPU

[Reproduction](BUILD.md#winpe-quad-build) · [Méthode de mesure](audit/winpe-nt.md)

`--quad --usb` s’est terminé avec le code 0 sur le WIM ARM64 d’origine. Les trois appels `CPU_ON` 64 bits ont visé les CPU 1, 2 et 3 dans cet ordre. Le noyau a repris les 1 093 accès MMIO et les 43 287 WFI observés sur le primaire. Pic résident de 2 970 Mio. Empreinte SHA-256 du WIM inchangée.

### Chargement des pilotes

Les pilotes `partmgr`, `volume`, `Ramdisk` et `disk` ont renvoyé zéro. Sur 71 retours de pilotes intégrés, seul `sacdrv` a renvoyé `0xc000025e`. Les trois appels `IopInitializeBootDrivers`, `IopInitializeSystemDrivers` et `IoInitSystem` ont renvoyé zéro. Le banc a relevé 36 passages dans `IopLoadDriver` et 277 060 appels SVC depuis EL0.

| Jalon | Secondes depuis l’entrée NT |
|---|---:|
| Première insertion de `smss.exe` | 305,6 |
| `winpeshl.exe` | 1 023,3 |
| `cmd.exe` | 1 056,4 |
| `wpeinit.exe` | 1 128,3 |
| Seconde lecture de l’invite vide, rangée de pixels 134 | 1 819,8 |

### Acquittements du CPU 2

L’ancienne VM s’était arrêtée avec une IPI en attente. Sur ce nouveau démarrage, le bit était à zéro à l’entrée dans `IoInitSystem`. La première attente observée ensuite a été suivie du passage du compteur de 90 à 91 en 8,97 ms. Les 34 853 attentes échantillonnées ont toutes été suivies d’une hausse du compteur. Intervalle maximal observé de 17,88 ms. Aucun bit en attente sur le CPU 2 à la fin. Ces intervalles dépendent du découpage de l’émulation. Ils ne permettent pas de connaître le devenir de l’IPI sur l’ancienne VM.

### Console USB

Le CPU 3 a écrit les registres du distributeur pour le SPI 857. Le CPU 0 a acquitté 84 interruptions USB, dont 40 avant la frappe. Windows a lu les descripteurs 1, 2 et 34. Les 44 rapports HID sont arrivés dans l’ordre prévu. Pour chaque commande, les contrôles portent sur l’écho avant Entrée, le texte de la réponse, le retour de l’invite et les variations des compteurs de PPI 18.

| Commande | Réponse | CPU 0 | CPU 1 | CPU 2 | CPU 3 | Rapports |
|---|---|---:|---:|---:|---:|---:|
| `ver` | `Microsoft Windows [Version 10.0.26100.1]` | 503 | 188 | 493 | 278 | 8 |
| `cd` | `X:\Windows\System32` | 365 | 299 | 246 | 79 | 6 |
| `echo test 6040` | `test 6040` | 827 | 716 | 707 | 539 | 30 |

Le mode automatique a été exécuté. La saisie guidée à quatre CPU reste à tester. Les 73 tests Python généraux, 40 tests du moteur, 41 contrôles C et les sondes PSCI et HID passent. Les cas simulés incluent un CPU figé pendant la frappe, une attente IPI trop longue, un bit effacé sans acquittement et une nouvelle demande après acquittement.

<a name="winpe-quad"></a>

## 30 décembre · Phase 1 de Windows PE sur quatre CPU émulés

[Reproduction](BUILD.md#winpe-quad-build) · [Choix et limites](audit/winpe-nt.md)

Deux démarrages du WIM ARM64 d’origine ont atteint `IoInitSystem` avec le code de test 0. Le premier utilisait la copie de travail initiale. La répétition inclut le contrôle des identifiants en cas d’admission tardive. XHC1 est désactivé dans la DSDT en RAM. La MADT annonce quatre GICC actifs. Le noyau a émis trois appels `CPU_ON` 64 bits depuis EL1t, ciblant successivement les CPU 1, 2 et 3. Le banc a vérifié les phases 4, 6 et 8, les contextes, les entrées en EL1h et les retours du primaire. Les quatre moteurs ont repris après WFI.

| Acquittements de PPI 18 à l’arrêt | CPU 0 | CPU 1 | CPU 2 | CPU 3 | Pic résident |
|---|---:|---:|---:|---:|---:|
| Premier essai | 33 742 | 27 324 | 27 311 | 27 349 | 2 942 Mio |
| Répétition | 33 353 | 27 606 | 27 566 | 27 609 | 2 944 Mio |

Les deux arrêts sont déclenchés par le CPU 1 à l’entrée dans `IoInitSystem`. Le transport n’a signalé aucune route IPI manquante. Lors du second arrêt, une IPI restait en attente sur le CPU 2. Son acquittement ultérieur n’est pas observé. Ces essais s’arrêtent avant le retour de la routine, le passage en mode utilisateur et la première commande.

Hors média, les sondes EL1t et EL1h passent avec deux puis quatre moteurs, avec et sans XHC1. Pour quatre moteurs, le primaire appelle les CPU dans l’ordre 1, 3, 2 avec des adresses et des contextes distincts. Trois relevés successifs montrent la progression des quatre compteurs et leur visibilité depuis chaque moteur. Le profil USB synthétique teste le masque et la priorité du SPI 857. Il ne fait intervenir aucun pilote Windows.

Les 73 tests Python généraux, 37 tests du moteur et 41 contrôles C passent. À cette étape, le profil acceptait uniquement `--quad --phase1`. Les modes prolongés sont décrits plus haut. L’empreinte du WIM est inchangée.

<a name="winpe-guide"></a>

## 30 décembre · Retour arrière et pause à deux CPU

[Reproduction](BUILD.md#winpe-pair) · [Méthode](audit/mu-hid.md)

Le scénario `--dual --usb-interactive` s’est terminé avec le code 0 sur le WIM d’origine. La seconde lecture de l’invite vide a eu lieu à 1 318,7 s depuis NT. Le banc vérifie l’écho avant Entrée, le texte de la réponse et le retour à l’invite. Pour les commandes 1 et 6, il exige aussi l’affichage de `vev` avant Retour arrière, puis de `ver` une fois la faute corrigée.

| Saisie | Pause avant la ligne | Durée | PPI 18 CPU 0 | PPI 18 CPU 1 | Rapports HID | Résultat |
|---|---:|---:|---:|---:|---:|---|
| `:corriger` | 27,3 s | 3,3 s | 578 | 599 | 12 | Version 10.0.26100.1 |
| `cd` | 74,0 s | 2,7 s | 336 | 309 | 6 | `X:\Windows\System32` |
| `dir /b cmd.exe` | 0 s | 8,2 s | 953 | 859 | 30 | `cmd.exe` |
| `echo test 6040` | 9,9 s | 8,0 s | 971 | 631 | 30 | `test 6040` |
| `ver` | 0 s | 2,6 s | 454 | 240 | 8 | Version 10.0.26100.1 |
| `:corriger` | 0 s | 4,3 s | 522 | 418 | 12 | Version 10.0.26100.1 |

Pendant la pause de 74 s, le terminal a refusé une ligne inconnue. Le compteur USB est resté à 51 pendant que les deux minuteurs progressaient. Les 98 rapports ont été vérifiés dans l’ordre. Le total de 137 interruptions acquittées comprend les 39 interruptions précédant la saisie. Les durées incluent l’émulation du clavier et la vérification d’écran.

Le pilote intégré `sacdrv` a de nouveau renvoyé `0xc000025e`. Les trois routines d’initialisation des E/S ont renvoyé zéro. Pic résident de 2 971 Mio. Empreinte SHA-256 du WIM inchangée. Les 35 tests du moteur incluent la détection d’un CPU inactif pendant une commande même si son minuteur avait avancé pendant l’attente.

<a name="winpe-dual-run"></a>

## 29 décembre · Deux CPU actifs après le retour de PSCI

[Reproduction](BUILD.md#winpe-pair) · [Choix du moteur et incidents](audit/winpe-nt.md)

- Deux compilations séparées du profil m1n1 donnent les mêmes empreintes pour les fichiers brut et Mach-O du [manifeste](audit/t6040-winpe-pair.sha256).
- Le premier essai avec le correctif GICD a atteint `IoInitSystem`, puis 71 retours de pilotes intégrés, dont 70 nuls. Le CPU 1 a écrit les registres du SPI 857. Le CPU 0 a acquitté dix interruptions USB. Le périphérique a fourni ses descripteurs de périphérique et de configuration. Aucun rapport HID livré. Arrêt volontaire par STOP avec une attente WFI en cours, code 130.
- Après modification de WFI, les 34 tests du moteur passent. Ils couvrent le retour au répartiteur, le réveil sur échéance, le changement de traduction et la détection d’un CPU dont le compteur cesse de progresser.

Le témoin `--dual --phase1` sans XHC1 se termine aussi avec le code 0. Le CPU 1 atteint `IoInitSystem` après un seul `CPU_ON` 64 bits. Au point d’arrêt, les CPU 0 et 1 ont respectivement acquitté 14 051 et 7 379 PPI 18. Ce témoin court s’arrête avant la console.

### Scénario automatique `--dual --usb`, code 0

Le média ARM64 d’origine est inchangé après le test (SHA-256 du WIM vérifié). Un seul `CPU_ON` 64 bits est observé. Sur les 71 retours de pilotes intégrés, seul `sacdrv` renvoie `0xc000025e`. Les trois routines `IopInitializeBootDrivers`, `IopInitializeSystemDrivers` et `IoInitSystem` renvoient zéro. Le banc compte 277 878 SVC depuis EL0. Pic résident de 2 955 Mio.

| Événement | Secondes depuis l’entrée NT |
|---|---:|
| Première insertion de `smss.exe` | 194,4 |
| `winpeshl.exe` | 670,9 |
| `cmd.exe` | 727,3 |
| `wpeinit.exe` | 763,9 |
| `DrvInst.exe` | 1 372,2 |
| Deuxième lecture de l’invite vide, rangée de pixels 134 | 1 423,2 |

Le contrôleur XHC1 fournit les descripteurs 1, 2 et 34. L’essai passe de 39 à 83 interruptions USB, toutes acquittées par l’AIC et le vGIC. Les 44 rapports d’appui et de relâchement sont reçus dans l’ordre prévu. Pour chaque commande, le banc vérifie la saisie avant Entrée, le texte de la réponse et la nouvelle invite.

| Saisie | Réponse visible |
|---|---|
| `ver` | `Microsoft Windows [Version 10.0.26100.1]` |
| `cd` | `X:\Windows\System32` |
| `echo test 6040` | `test 6040` |

| Acquittements de PPI 18 | CPU 0 | CPU 1 |
|---|---:|---:|
| Dernier relevé avant l’invite | 582 164 | 638 619 |
| Entre les réponses à `cd` et `echo test 6040` | 584 340 | 640 438 |
| Fin de session | 584 694 | 640 828 |

Les deux moteurs ont effectué chacun 521 560 tours. Le primaire a repris 24 901 WFI et 1 093 accès MMIO. Le test vérifie les compteurs d’activité et l’absence de perte signalée par le transport IPI. Cette exécution alternée ne mesure pas un débit parallèle. Le mode guidé à deux CPU reste à tester.

Régressions hors média Windows réussies avec 73 tests Python généraux, 41 contrôles C, les 34 tests du moteur, les sondes PSCI synthétiques EL1t et EL1h avec et sans XHC1 et le retour au shell après le test HID sous Mu.

<a name="winpe-dual-entry"></a>

## 29 décembre · Premier secondaire de Windows PE sous m1n1 et Mu

[Procédure](BUILD.md#winpe-nt-build) · [Diagnostic des contrôles de reprise](audit/winpe-nt.md)

- **Média ARM64 d’origine, sortie 0.** Deux GICC actifs, XHC1 désactivé dans la VM. `KeStartAllProcessors` émet un seul `CPU_ON` 64 bits depuis EL1t. Les trois phases SMP sont acquittées. Après ERET, le CPU 1 retrouve le contexte attendu en X0 et exécute huit instructions en EL1h depuis l’adresse demandée. Le CPU 0 rejoint l’instruction suivant le SMC en EL1t avec X0 nul.
- **Mesures à l’arrêt du primaire avant ERET.** 1 093 accès MMIO repris, 7 411 acquittements de PPI 18 et 7 412 passages FIQ. L’échéance CNTV était atteinte. Pic résident de 2 599 Mio sur le processus. Aucun test de charge ou d’invite à deux CPU.
- **Régressions.** 73 tests Python hors média, 41 contrôles C et 31 tests du moteur WinPE réussis. La sonde HID de Mu revient au shell. Empreinte du WIM conforme après le test.
- **Sans Windows.** La sonde reproduit l’appel depuis EL1t puis EL1h et relit le résultat `0x6041` dans la mémoire commune. Le lanceur refuse les combinaisons de `--dual-entry` avec `--all-cpus` ou `--usb-interactive` avant tout démarrage.

<a name="mu-hid"></a>

## 29 décembre · Énumération du clavier USB sur m1n1/Mu

[Procédure](BUILD.md#mu-hid) · [Diagnostic](audit/mu-hid.md)

- **Session interactive sur le WIM original** — Sortie 0. Deux observations de l’invite à 134 px, 1 198,2 s après l’entrée NT. Dans l’ordre, `cd` affiche `X:\Windows\System32`, `vev` corrigé par Retour arrière et `r` donne `Microsoft Windows [Version 10.0.26100.1]`, `dir /b cmd.exe` affiche `cmd.exe`, `echo test 6040` affiche `test 6040`, puis `ver` redonne la version. Retour à l’invite après chaque réponse. La ligne `cd&ver` a été rejetée avant la troisième commande. Fin par `:quit`.
- **Bilan interactif** — 43 appuis et 43 relâchements dans l’ordre. 135 IRQ, 135 lectures AIC et 135 EOIR, aucun événement en attente. 1 099 reprises MMIO et 558 reprises WFI. Pic résident de 2 448 Mio. Empreinte du WIM inchangée. Sur 71 retours de pilotes intégrés, le seul retour non nul est celui de `sacdrv` avec `0xc000025e`, déjà observé dans le profil sans USB. Les initialisations globales des pilotes et des E/S ont renvoyé zéro. Le test vérifie l’invite après `wpeinit` sans lire son code de sortie.
- **Régressions interactives** — 29 tests du moteur WinPE, dont trois nouveaux contrôles de saisie et de correction.
- **Scénario USB complet, révision `995e16e`** — Code de sortie 0. Le pilote de Windows PE ARM64 a lu le descripteur de rapport de 63 octets et envoyé SET_REPORT pour les voyants. La première invite stable apparaît à 134 px, 1 082,6 s après l’entrée NT. Les trois lignes, les réponses et le retour à l’invite ont été reconnus dans le framebuffer. La capture finale confirme `Microsoft Windows [Version 10.0.26100.1]`, `X:\Windows\System32` et `test 6040`.
- **Contrôles de fin** — 44 rapports pour 22 appuis et 22 relâchements, 93 entrées IRQ, 93 lectures AIC et 93 EOIR pour le SPI 857, aucun événement en attente. Les 52 WFI et les 1 099 accès MMIO interceptés ont repris. Pic résident de 2 194 Mio. Empreinte SHA-256 du WIM inchangée. Aucun agent de saisie ajouté à l’invité.
- **Régressions** — 26 tests du moteur WinPE sur charge synthétique, dont cinq sur le transport USB. Deuxième démarrage de la sonde HID sous Mu avec retour au shell. [Contrôles GitHub sans média](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/actions/runs/52600202389) réussis.
- **Hors média** — 73 tests Python et 41 vérifications en C réussis via `sh scripts/test.sh`, dont 12 tests du modèle de clavier.
- **Application UEFI** — Port 1, Enable Slot, Address Device, descripteur de périphérique (18 octets), configuration (9 puis 34 octets), HID (9 octets) et rapport (63 octets). Après SET_CONFIGURATION et SET_PROTOCOL, les deux lectures de 8 octets sur 0x81 ont renvoyé l’usage 0x19 puis zéro. Une interruption 857 acquittée, retour au shell.
- **Windows PE ARM64, clavier présent au démarrage** — Avec le WIM original, le noyau a lu le périphérique et la configuration contenant le descripteur HID. Les requêtes optionnelles de chaîne 0xEE et de qualificateur ont reçu STALL. Le pilote a désactivé l’emplacement, puis demandé à le réactiver. Arrêt volontaire du test après `smss.exe`, sans appel système EL0 observé. Onze acquittements du SPI 857, aucun rapport clavier.
- **Premier essai de saisie après correction de l’AIC et de BSR** — Le [journal de diagnostic](audit/mu-hid.md) distingue les deux réponses vérifiées de la troisième ligne mal saisie. À l’expiration du délai de 1 300 s, 42 rapports transmis et 91 interruptions acquittées. La troisième commande n’a pas été exécutée.

<a name="mu-xhci"></a>

## 29 décembre · Commande xHCI et SPI 857

Le [test Mu](BUILD.md#mu-xhci) démarre le FD 42 bits natif. La DSDT active conserve XHC1 à `0x502280000` avec l’interruption 857. La sonde vérifie le résultat de la commande No-Op dans la file d’événements avant d’ouvrir le masque local.

| Scénario | Lectures AIC | Résultat dans Mu |
|---|---:|---|
| Normal | 1 | Acquittement du minuteur 17 puis du SPI 857 et retour au shell |
| Groupe 1 retardé | 1 | Les deux interruptions restent en attente jusqu’à la réouverture du groupe |
| Interruption xHCI masquée | 0 | Événement présent, expiration attendue de la sonde, retour au shell |

Les deux scénarios positifs contrôlent aussi les minuteurs des onze secondaires émulés. Chaque démarrage relève 2 983 accès GICD, 116 accès GICR et aucun accès GICC. Les trois témoins du profil initial sur le SPI 89 passent. Trois constructions du profil corrigé donnent les [mêmes empreintes](audit/t6040-xhci.sha256).

La suite hors média passe avec 61 tests Python et 41 contrôles C. Les neuf tests du modèle couvrent notamment les masques, la reprise après un second événement, la saturation de la file, les adresses hors RAM et les registres inconnus. [Diagnostic de la première liaison refusée et limites](audit/mu-xhci.md).

<a name="winpe-hid"></a>

## 29 décembre · Clavier USB sous QEMU virt et EDK2

Le premier essai exploratoire a corrigé `vex` et obtenu trois réponses. Deux démarrages à froid ont ensuite validé le [test reproductible](BUILD.md#clavier-usb-virtuel-sous-qemu) sur un CPU en TCG.

| Mode | Saisie | Contrôle |
|---|---|---|
| Automatique | `vev`, Retour arrière, `r`, Entrée, puis `cd` et `echo test 6040` | Faute puis correction visibles avant Entrée, trois réponses et trois retours à l’invite |
| Interactif | `cd`, `echo test 6040`, `ver`, `ver`, `cd`, `echo test 6040` | Deux premières commandes séparées, quatre lignes enchaînées, six réponses et dernière invite vide à y = 454 |

Les réponses attendues sont `X:\Windows\System32`, `test 6040` et `Microsoft Windows [Version 10.0.26100.1]`. Le WIM conserve son SHA-256 `673bfc827157c76000abedc7ccdc39489cc85d66fe0931a871efe52279bb346e`. Les deux tests se terminent avec le code 0. Le retour de l’invite après `wpeinit` ne donne pas son code de sortie.

Les 52 tests Python et 41 contrôles C de `scripts/test.sh` passent. Les huit nouveaux tests hors média couvrent entre autres le curseur partiel, une ancienne invite, les événements appui/relâchement, les lignes incomplètes et le refus de continuer sans réponse. [Périmètre du clavier USB](audit/winpe-hid.md).

<a name="winpe-nt"></a>

## 29 décembre · Défilement dans la console Windows PE

Le [scénario de 16 commandes](tests/winpe_scroll.txt) a été exécuté dans un seul `cmd.exe`. Les 14 premières lignes ont été placées dans le terminal, puis `dir /b cmd.exe` et `echo openboot 16` ont été saisies séparément après les deux listes de 13 fichiers. Six listes de 3, 3 et 13 fichiers, chacune lue deux fois, et dix réponses courtes donnent 48 lignes non vides. Le déplacement cumulé de la fenêtre atteint 56 lignes. Le retour de `wpeinit` est nul. La sonde ARM64 de 5 632 octets (`ffc4d0ddb686420e9bc73b3d0dc3f0fd7465bf2ea144c6a2491be562779f0a50`) a rendu `0x4f424b00` et le test a terminé avec le code 0.

Sur le primaire émulé, le banc relève 288 637 SVC depuis EL0, 635 486 acquittements de PPI 18, 1 093 reprises MMIO et 292 reprises sur 292 WFI. Pic résident de 2 900 Mio. L’empreinte du WIM original est inchangée. La première analyse du BMP cherchait l’invite une ligne trop haut. Après correction, la relecture retrouve la dernière invite à 550 px et les trois anciennes à 134, 198 et 390 px. Le témoin à 620 s reste négatif.

Les 44 tests Python et 41 contrôles C de `scripts/test.sh`, les 21 tests du moteur et le contrôle de PPI 17 passent. Le banc synthétique couvre aussi les listes tronquées ou dupliquées, le refus d’agrandir le tampon, les changements de largeur et une sortie trop longue. [Procédure](BUILD.md#rejouer-le-défilement-de-la-console) · [Conception et limites](audit/winpe-nt.md).

## 29 décembre · Terminal de la VM

Le troisième démarrage avec `--interactive` valide les cinq commandes du [README](README.md) dans l’ordre indiqué. Le banc a refusé `help` après la deuxième réponse et proposé à nouveau le troisième emplacement. La sonde a relevé le nom de `cmd.exe` dans le disque en RAM et a confirmé deux messages distincts. La capture GOP montre les cinq commandes, leurs réponses et la dernière invite à 390 px. Le WIM d’origine conserve son SHA-256.

Le noyau a lancé `wpeinit.exe` à 499,9 s et la sonde à 1 032,9 s. Le test s’est terminé avec le code 0 après 275 669 appels SVC depuis EL0, 587 822 acquittements de PPI 18, 1 093 reprises MMIO et 357 reprises sur 357 WFI. Pic résident de 3 074 Mio. Le test valide l’interface de console de ce WIM sur un CPU émulé.

Les [huit tests de terminal](tests/test_winpe_terminal.py) vérifient les lectures fragmentées, l’ordre des réponses, le refus des lignes non prises en charge, la fin de flux et la limite de cinq commandes. Les [tests de la sonde](tests/test_winpe_interactive.c) simulent neuf scénarios et refusent onze lignes, avec des contrôles de la position du curseur, de l’écho et des envois incomplets. Avec les essais précédents, `sh scripts/test.sh` passe 37 tests Python et 37 contrôles en C.

Le moteur ARM64 passe 21 tests, dont trois nouveaux contrôles. Les requêtes marquées passent uniquement en EL0. Les six séquences d’accès au registre du minuteur conservent les bits attendus. Le réveil WFI à 500 ms échouait avant l’ajustement du délai. Les [deux premiers essais du terminal](audit/winpe-nt.md) restent en échec, même si le second a affiché les réponses à trois commandes. Empreinte de la sonde interactive ARM64 de 5 120 octets, `2f583759021f106963367cf80481f17d743a742e78f82fbe79d52f4835724f48`.

## 29 décembre · Régressions de la console sans média

[Dix scénarios](tests/test_winpe_console.py) utilisent des motifs synthétiques et un faux moteur. Ils couvrent la commande de démarrage seule, une invite ancienne suivie de texte, une commande saisie, le curseur, une ligne initiale inconnue, les quatre noms de programmes et les trois secondes d’intervalle, la perte ou le déplacement du candidat, l’arrêt par fichier ou signal et la conservation des erreurs ordinaires.

[Résultat du commit `fb537dc`](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/actions/runs/52534856547) sur Linux, 16 tests réussis. Les dix contrôles de la console et de l’arrêt ont pris 0,455 s, les six contrôles du disque virtuel 0,140 s. Les trois fichiers Python du banc ont passé la vérification syntaxique. Le test de capture vérifie un BMP synthétique, y compris les refus d’en-tête et de longueur. La comparaison amont signale deux références à examiner sur douze. Le test ne lance ni Mu ni Windows.

## 29 décembre · Retour de la commande de démarrage

Le lecteur BMP refuse la capture à 620 s (code 1). Sur un nouveau démarrage sans modification du WIM, `--continue` a relevé `cmd.exe` à 511,7 s, `wpeinit.exe` à 541,2 s et `DrvInst.exe` à 1 053,5 s. À 1 096,4 s après l’entrée NT, la seconde observation de l’invite vide a arrêté le moteur. La dernière ligne est à 134 px. Relecture BMP positive (code 0). Le test a compté 272 765 SVC depuis EL0, 616 865 acquittements de PPI 18 et 1 093 reprises MMIO. Pic résident de 2 947 Mio. Les démarrages suivants disposent de 1 300 s pour éviter de dépendre d’une marge de 3,6 s.

Les [18 contrôles du moteur](tests/test_winpe_vectors.py) passent. Un invité exécute une boucle AArch64 sans rappel Python après avoir déclenché la création de `STOP`. Le moteur s’arrête avant le délai de deux secondes, le surveillant se termine et le contexte signale 130. Ce contrôle ne teste pas l’éjection du disque.

Les [17 contrôles en C](tests/test_winpe_keys.c) couvrent les huit événements ordonnés, l’absence d’invite, le curseur déplacé, les accès incomplets, la mauvaise version, l’écho absent et trois états du retour de démarrage. Les trois nouveaux [tests du média](tests/test_mu_media.py) refusent une mauvaise empreinte, une commande initiale inattendue et une copie dont la sonde diffère. Les 29 tests Python de `scripts/test.sh` passent. La construction ARM64 et la relecture de la copie avec wimlib ont réussi sur le SSD. Empreinte de la sonde `b2447d1621ce3ba28ca12b46bb90ed407f0bc6b5c166f8ae111579aae7790aa1`.

## 29 décembre · Première commande de la console en émulation

`--keys` a observé `wpeinit.exe` à 531,6 s et la sonde à 1 072,5 s après l’entrée NT. Le code `0x4f424b00` indique un retour nul du programme de démarrage, huit événements acceptés et une réponse complète. Le test s’est terminé avec le code 0. La capture montre `ver`, `Microsoft Windows [Version 10.0.26100.1]` et une nouvelle invite. Pic de 3 268 Mio, 273 153 SVC depuis EL0, 606 150 acquittements de PPI 18 et 1 093 reprises MMIO. L’empreinte du WIM d’origine a été vérifiée à nouveau après l’essai. Le contrôle séparé de PPI 17 a retrouvé `HCR_EL2` à `0x300800c2039` après acquittement.

La première relecture du BMP a pris le curseur pour du texte. Après correction, le lecteur refuse toujours le témoin de 620 s et reconnaît les invites à 134 px sur le média intact et 198 px après la commande. Les onze tests synthétiques du lecteur et de l’arrêt passent, y compris le rejet d’un rectangle partiel. La correction a été vérifiée en rejouant les captures. La lecture des caractères pendant la commande utilise l’API de console, indépendante du rendu.

## 24 décembre · Noyau Windows PE sur un cœur émulé

Le [diagnostic NT](audit/winpe-nt.md) détaille les exceptions, les changements apportés à la plateforme et les limites du banc.

| Contrôle | Observation |
|---|---|
| m1n1 du profil WinPE | Deux constructions avec les mêmes empreintes. |
| Dix-sept tests ciblés | SVC, BRK, instruction non définie, retour après faute de page, découverte du GIC, priorités, compteur de cycles, registres de minuteurs, MADT à un CPU, validation des syndromes de faute, masquage indépendant des PPI, séparation du masque CNTV en EL2 et lecture bornée des noms. Contrôles supplémentaires des limites de la RAM, du bit VI, du réveil WFI et de SVC en EL0. |
| Démarrage avec douze CPU déclarés et un moteur | GICv3 initialisé, PPI 18 acquittée, retour de la mise à zéro d’une page. |
| Poursuite après correction du compteur de cycles | Phase 1 atteinte, puis arrêt NT sur le refus PSCI de démarrer un secondaire. |
| Un seul CPU activé dans la MADT | Retour de `KeStartAllProcessors` sans `CPU_ON`, puis entrée dans `IoInitSystem` et `IopInitializeBootDrivers`. |
| Avant séparation du masque CNTV, 130 secondes après l’entrée NT | 1 093 reprises MMIO. Trois acquittements de la PPI 18 et un de la SGI 0. Délai atteint dans `KeZeroPages` sans invite vérifiée. |
| `--drivers` avec quota NT distinct | 17 099 passages à l’écriture de CNTV_CVAL, 17 096 acquittements de la PPI 18 et 1 093 reprises MMIO. Sur 11 retours, 10 codes nuls et un `0xC000025E`. |
| Répétition avec le nom des services | 17 383 interruptions CNTV acquittées. `sacdrv` renvoie `0xC000025E`, puis `vdrvroot` renvoie zéro. Arrêt volontaire à ce retour. |
| Diagnostic prolongé avec le masque séparé, avant le quota distinct | Arrêt par le surveillant mémoire au-delà de 4 Gio, après le début du chargement des pilotes. |
| Fin de lecture du média avec une PPI 17 en attente | HCR_EL2 passe de `0x300800c20b9` à `0x300800c2039` après acquittement et réarmement par Mu. |
| RAM haute de 1 792 Mio et DSDT intacte | 58 retours nuls sur 59, puis accès hors vGIC à la base de XHC1. Pic de 2 946 Mio. |
| XHC1 absent, ancien quota d’interruptions | 70 retours nuls sur 71, dont ceux de `Ramdisk` et `disk`. Retour nul de `IopInitializeBootDrivers`, entrée dans `IopInitializeSystemDrivers`, puis arrêt sur WFI après 56 320 FIQ. Pic de 2 955 Mio. |
| Diagnostic NT de 280 s | 70 retours nuls sur 71, 25 passages par `IopLoadDriver`, trois retours nuls des routines d’E/S, 9 392 SVC depuis EL0. 147 526 acquittements de la PPI 18 et 1 093 reprises MMIO. Délai atteint après la tentative de création de `services.exe`. |
| Contrôles hors média | 15 tests ordinaires réussis. Génération répétée des sources Unicorn WinPE et multi à partir des sources intactes. |
| Diagnostic interrompu à 620 s | 158 495 SVC depuis EL0, 342 731 acquittements de la PPI 18, 1 093 reprises MMIO. Fenêtre `cmd.exe` affichant `X:\Windows\System32>wpeinit`. Le contrôle d’invite vide rejette cette image. |
| Régression séparée sous Mu | Sur douze CPU, quatre paires de SGI, huit acquittements et contrôle GICR distant réussis. |

Le 24 décembre, cet essai n’avait pas encore atteint le retour à l’invite. Aucun essai de démarrage matériel.

<a name="winpe"></a>

## 24 décembre · Mu recompilé et média Windows PE ARM64

| Contrôle | Résultat observé |
|---|---|
| FD 42 bits | 30 965 760 octets identiques dans la VM, sur le SSD et à l’adresse de départ de Mu. MADT embarquée puis active vérifiées. |
| FAT32 sans GPT | Entrée de `BOOTAA64.EFI` atteinte. Retour `0x8000000000000002` avant les trois ouvertures. |
| GPT, partition EFI FAT32 | Chargement à `0x10000000`. Première instruction exécutée à `0x1003e130` en EL1h. Ouvertures du BCD, du WIM et du SDI confirmées. |
| Transfert sur le primaire | `winload.efi` à `0xd7e4c8`, `ExitBootServices` renvoie zéro, empreinte du premier bloc de `ntoskrnl.exe` vérifiée après traduction. |
| Charge Mu séparée | 12 CPU sur 8 secondes, 50 SMC, 4 paires de SGI, 8 SGI acquittées, écritures GICR distantes puis retour au shell. |

Les [commandes de reproduction](BUILD.md#winpe-build) utilisent un média local. Le [protocole](audit/winpe.md) détaille les empreintes, le témoin et les limites. Aucun test de console Windows ni de démarrage matériel.

Les 15 tests ordinaires incluent 6 contrôles du média synthétique. Les 4 contrôles du profil GIC 42 bits, les 15 contrôles du volume Mu de référence et les trois scénarios GICv3 de l’ancien FD passent également.

<a name="psci-gic"></a>

## 24 décembre · PSCI, SGI simultanées et GICR distant

| Mesure en émulation | Essai court | Essai long |
|---|---:|---:|
| Durée sur l’hôte | 12,07 s | 60,43 s |
| Appels SMC dans Mu | 50 | 50 |
| Relevés avec progression des 12 calculs et minuteurs | 12 | 60 |
| Itérations de calcul vérifiées | 204 988 416 | 1 104 093 184 |
| PPI 17 acquittés sur les 12 CPU | 3 670 | 16 497 |
| Envois simultanés depuis les CPU 1 et 2 | 6 paires | 30 paires |
| SGI acquittées sur le CPU 11 | 12 | 60 |
| Écritures GICR du CPU 3 vers le CPU 11 | 9 | 45 |
| IPI acquittées après regroupement | 17 | 80 |

Les 94 contrôles de régression relancés avec ces deux essais ont réussi. Ils couvrent les 88 vérifications de base et de profil décrites [ici](#sync42), un démarrage [PSCI avec minuteurs](tests/test_psci_timer.py) de trois secondes et les cinq essais [GICv3 et SGI](#gicv3-sgi). Le total de cette campagne est de 96 contrôles. Les autres essais historiques restent documentés séparément.

Les deux démarrages contrôlent les 11 transitions ON_PENDING vers ON, les erreurs de route, les priorités, les calculs finaux et le retour au shell. Les 113 accès GICR du primaire et les tables ACPI actives ont été contrôlés dans chaque essai. Aucun accès GICC. Les nombres de PPI et d’IPI dépendent de l’ordonnancement. Le test exige chaque SGI attendue, sans livraison parasite.

[Reproduction](BUILD.md#multi-build) · [Scénario, diagnostics et limites](audit/psci-gic.md) · [Test](tests/test_psci_gic.py)

<a name="gicv3-sgi"></a>

## 24 décembre · pilote GICv3 de Mu et SGI · 111 contrôles ciblés

| Série | Nombre | Résultat en émulation |
|---|---:|---|
| [Régressions](#ipi-icc) | 106 | Contrôles de base, mémoire, profils 36 et 42 bits, IPI et interface ICC. |
| [Pilote GICv3 de Mu](tests/test_hv_gicv3.py) | 3 | Source absente, normale et retardée. 116 accès GICR du primaire par démarrage, aucun accès GICC. Avec livraison, douze PPI 17 et un SPI 89 acquittés une seule fois. |
| [SGI en attente](tests/test_hv_sgi.py) | 1 | Les deux envois ciblés vers les CPU 9 et 11, puis la diffusion, donnent 15 émissions d’IPI, 13 SGI distantes traitées et une SGI locale. Les deux cibles traitent la SGI 5 avant la 7. |
| [SGI en exécution](tests/test_hv_sgi.py) | 1 | Onze secondaires déjà en EL1 reçoivent chacun la SGI 7. Mu traite la SGI 3 du primaire. La liste vide, le cluster absent et le bloc Aff0 non pris en charge ne déclenchent aucun envoi. |

Les cinq nouveaux essais retrouvent le shell UEFI. Les deux essais SGI contrôlent aussi les bits d’activation, les priorités propres à chaque trame et la suppression d’une seconde demande pendant le traitement de la première. En fin de mesure, les registres de liste sont vides et la lecture IAR1 des secondaires renvoie 1023.

[Procédure](BUILD.md#sgi-build) · [Périmètre et limites](audit/gicv3-sgi.md)

<a name="ipi-icc"></a>

## 24 décembre · IPI et interface CPU GICv3 · 106 contrôles ciblés

| Série | Nombre | Observation en émulation |
|---|---:|---|
| [Régressions 36 et 42 bits](#sync42) | 98 | 88 contrôles de base et de profil, 4 essais 36 bits et 6 essais du profil coopératif et de Mu en adresses hautes. |
| [Synchronisation par IPI](tests/test_window_ipi.py) | 2 | 16 changements avec contrôle des cellules, 176 IPI et 192 TLBI. Puis 64 changements sans confirmation invitée, 704 IPI et 768 TLBI. |
| [Pannes IPI](tests/test_window_ipi.py) | 3 | Retard avant arrêt, retard avant invalidation et route absente. Aucune publication après expiration. Si la route manque, 11 cœurs restent en EL2 et la cible en EL1 conserve son ancienne traduction. |
| [Registres ICC et Mu](tests/test_hv_icc.py) | 3 | Source absente, normale et retardée. Trois retours au shell. Dans chaque cas avec livraison, le banc vérifie 22 accès système sur chacun des 11 secondaires, 12 PPI et un SPI acquittés une seule fois. |

Un essai sans confirmation invitée a expiré au 14ᵉ changement avec 50 millions d’itérations de collecte, sans panne injectée. Les 12 entrées étaient observées en fin de mesure, avec 13 invalidations par cœur. Le budget des cas normaux passe à 100 millions. Les injections conservent 50 millions. Les cinq répétitions consécutives du banc IPI ont abouti et comptent une seule fois. La cause du retard reste ouverte. Ces budgets de boucle ne constituent pas une mesure de latence matérielle.

[Reproduire les essais](BUILD.md#ipi-build) · [Périmètre du modèle et limites](audit/ipi-icc.md)

<a name="sync42"></a>

## 24 décembre · rendez-vous coopératif et plan 42 bits · 98 contrôles

| Série | Nombre | Résultat |
|---|---:|---|
| Régressions | 84 | 47 tests de base, dont hv_init, PSCI et retrait, puis 15 sur Mu, 8 sur la topologie, 7 sur les affinités et 7 sur le support EFI. |
| [Profil 42 bits](tests/test_gic42.py) | 4 | Carte MMIO, compilation de la MADT, séparation des deux plans et refus du profil J313. |
| Profil 36 bits | 4 | Un essai mémoire à douze moteurs et trois retours au shell avec le distributeur initial. |
| [Rendez-vous m1n1](tests/test_window_auto.py) | 3 | 16 changements, 192 SMC et 192 TLBI. Deux expirations ciblées gardent les douze moteurs en EL2. Les cinq répétitions après ajustement du budget sont comptées une seule fois. |
| [Démarrage Mu adapté en RAM](tests/test_hv_high.py) | 3 | Par essai, 3 330 accès GICD et douze lectures GICR_TYPER en ordre depuis la sonde EFI. Retour au shell avec source absente, normale et retardée. Les deux livraisons réunissent douze PPI et un SPI. |

La [procédure](BUILD.md#sync42-build) distingue la compilation des tables, la simulation et la reconstruction complète de Mu qui reste à faire. Voir les [limites et l’expiration prématurée](audit/sync42.md).

<a name="memory-vgic"></a>

## 24 décembre 2026 · mémoire et distributeur · 56 contrôles ciblés

| Série | Résultat et critère |
|---|---|
| Régressions | 47 réussites. Neuf tests hors ligne, puis hv_init (6), secondaires (10), PSCI (14), retrait (7) et échéance de surveillance (1). |
| Profil minuteur précédent | 5 réussites avec le profil park. Console, périodes, priorité retardée, livraison normale et absence de source. |
| [Mémoire partagée](tests/test_window_smp.py) | 1 essai. Douze moteurs, 17 tours, 2 448 lectures incluant la cellule locale et 192 TLBI. Sur les 16 transitions, un arrêt puis une invalidation retardés empêchent de passer trop tôt à l’étape suivante. |
| [Distributeur Mu](tests/test_hv_dist.py) | 3 essais. Le primaire effectue 3 330 accès GICD par essai. Avec et sans délai de priorité, les douze PPI 17 et le SPI 89 sont acquittés chacun une fois. Sans événement AIC, la sonde renvoie EFI_TIMEOUT sans faux succès. Les trois essais retrouvent le shell et valident ACPI et HOB. |

Les [deux constructions](BUILD.md#dist-build) donnent les mêmes empreintes pour m1n1.bin et m1n1.macho. Les avertissements de compilation de fatfs, dcp_iboot et hv_exc subsistent. Les [limites du banc](audit/memory-vgic.md) excluent une validation de la cohérence matérielle ou de Windows PE.

## Historique des contrôles

La [suite avec arrêt et charge](#halt-mu) comprend 282 contrôles témoins. Le 23 décembre 2026, la régression étendue en a réussi **309**, puis la variante de quarantaine a réussi **10 essais supplémentaires**. Les répétitions ne sont pas cumulées.

<a name="command-recovery"></a>

## Relève pendant une commande UEFI · 23 décembre 2026

Construire la [variante de commande](BUILD.md#build-command). Les arguments `park`, `mu`, `fd` et `acpi` sont ceux du [banc de relève](#shell-failover). Lancer les essais un à un pour limiter la charge hôte.

~~~sh
. scripts/env.sh
(
    set -eu
    export OB_UC_EL2=timer OB_TIMER_PARK=1 OB_LOAD_REST_MS=250
    for mode in normal single dual late timer arbiter triple before after stack lost loststack revoked race committed; do
        python3 -u -B tests/test_command_recovery.py "$mode" "$park" "$mu" "$fd" "$acpi"
    done
)
~~~

| Mode | Injection après deux intervalles | CPU attendu à la sortie |
|---|---|---|
| `normal` | Reprise immédiate au même point de mesure | 0 |
| `single` | CPU 0 gelé | 1 |
| `dual` | CPU 0 et CPU 1 immobilisés ensemble | 2 |
| `late` | Même double gel puis retour des deux CPU | 2, y compris après les retours |
| `timer` | CPU 0 gelé et arrêt du réarmement du CPU 1 | 2 |
| `arbiter` | CPU 2 gelé, CPU 0 actif | 0 |
| `triple` | Gel simultané des CPU 0, 1 et 2 | 3 |
| `before` | CPU 0 et 1 gelés, CPU 2 retenu avant la réservation jusqu’à celle du CPU 3 | 3 |
| `after` | CPU 0 et 1 gelés, CPU 2 suspendu pendant 2,1 s juste après la réservation | 2 |
| `stack` | CPU 0 et 1 gelés, CPU 2 suspendu pendant 2,1 s juste après la restauration de SP | 2 |
| `lost` | CPU 0 et 1 gelés, CPU 2 arrêté après réservation | 3 |
| `loststack` | Même double gel, CPU 2 arrêté après chargement de SP | 3 |
| `revoked` | CPU 2 de retour après l’invite du CPU 3 | 3 |
| `race` | CPU 2 valide au moment où le CPU 3 tente la révocation | 2 |
| `committed` | CPU 2 suspendu pendant 4,1 s après validation finale | 2 |

Le [test](tests/test_command_recovery.py) vérifie que la commande est déjà en cours, qu’un demi-lot est calculé et que le dernier lot publié est exact. Il exige un seul envoi de la commande, un seul début, un seul résultat de 140 737 496 743 936 et une réponse du shell à la commande de contrôle. Dans le cas tardif, une nouvelle commande suit le retour des deux cœurs. Les compteurs de calcul et d’interruption sont comparés pour chaque travailleur. Les sommes finales sont vérifiées séparément.

**67 contrôles ciblés réussis.** La campagne comprend les quinze essais de commande, les cinq essais de retrait et de relève du profil précédent et les 47 contrôles locaux ou en émulation. Les dix variantes de la sonde PSCI compilent. Les répétitions et compilations ne sont pas cumulées.

Le [banc de reprise sous verrou](audit/lock-recovery.md) vérifie que le CPU 4 rencontre le verrou avant et pendant la panne, continue son travail et lit la bonne somme et le bon auteur après libération. Il contrôle séparément le propriétaire provisoire et la validation finale de la pile.

**Campagne précédente, 62 contrôles ciblés réussis.** La campagne comprend les dix premiers scénarios du tableau, les cinq essais de retrait et de relève du profil précédent et les 47 contrôles locaux ou en émulation détaillés ci-dessous. Les répétitions ne sont pas cumulées.

Le [rapport de triple panne](audit/arbiter.md) détaille les échéances et la réservation de la pile. Le banc vérifie l’unicité du gagnant et la progression des autres cœurs avant et après le retour de la console.

**Campagne précédente avec arbitre fixe, 58 contrôles ciblés réussis.** La campagne regroupe les cinq premiers scénarios du tableau, six essais Mu antérieurs (retour du primaire, deux retraits avec retour tardif et trois essais de relève du shell) et 47 contrôles locaux ou en émulation (9 de base, 6 d’initialisation, 10 de démarrage secondaire, 14 PSCI, 7 de retrait et 1 de délai). Les dix variantes de la sonde PSCI compilent également. Les compilations et les répétitions sont exclues du total.

[Résultats et limites de la reprise](audit/command-recovery.md).

<a name="shell-failover"></a>

## Relève du shell UEFI et minuteur des cœurs retirés · 23 décembre 2026

**59 contrôles ciblés réussis.** La série comprend 47 contrôles locaux et EL2 dont le délai hôte, la reprise sur le primaire avec le profil précédent, cinq essais de minuteur depuis hv_init, le gel non confirmé du CPU 5 et les cinq essais ci-dessous. Les répétitions ne sont pas cumulées.

Construire le [profil avec arrêt de CNTP](BUILD.md#build-failover). Les variables `mu`, `fd` et `acpi` sont les mêmes que dans les [essais de gel](#watch-primary). Les parenthèses isolent les paramètres du profil.

~~~sh
. scripts/env.sh
(
    set -eu
    export OB_UC_EL2=timer OB_TIMER_PARK=1 OB_LOAD_REST_MS=250
    python3 -u -B tests/test_timer_watch.py thaw 11 13 "$park" "$mu" "$fd" "$acpi"
    python3 -u -B tests/test_timer_watch.py overlap 11,2,5 16 "$park" "$mu" "$fd" "$acpi"
    for mode in normal frozen late; do
        python3 -u -B tests/test_shell_failover.py "$mode" "$park" "$mu" "$fd" "$acpi"
    done
)
~~~

Les deux premiers essais exigent un minuteur désactivé avant le retrait du masque invité et à l’entrée en attente EL2. Les trois suivants vérifient l’identité du CPU à chaque invite, le vecteur de Mu, la consommation de la commande UART et sa réponse, la progression individuelle des dix travailleurs et leurs sommes finales.

- `normal` termine la charge sur demande du banc. Le shell reste sur le CPU 0 et aucune alerte ne doit apparaître.
- `frozen` suspend le CPU 0 après deux intervalles. Le CPU 1 doit rendre le shell et répondre à `echo OB_REPRISE_OK` pendant le gel.
- `late` laisse revenir le CPU 0 après la première commande. Il doit rejoindre WFE en EL1 avec CNTP coupé. Le CPU 1 doit encore répondre à `echo OB_CPU1_SEUL`.

Consulter le [rapport et les limites](audit/shell-failover.md). Les mesures sont propres au banc.

<a name="watch-primary"></a>

## Pannes successives, gel complet et surveillance du primaire · 23 décembre 2026

**60 contrôles ciblés réussis après relance.** Le bilan comprend 46 contrôles locaux et EL2 (9 locaux, 6 initialisations, 10 entrées secondaires, 14 contrôles PSCI et 7 retraits), sept scénarios Mu existants et les sept ci-dessous. Sur les quatorze essais Mu, treize retrouvent le shell. Le gel persistant du primaire se termine volontairement sans shell. Un premier [arrêt au démarrage PSCI](audit/watch-primary.md#limites-et-diagnostic) a nécessité une relance. Le scénario concerné et la série de régression sont ensuite passés. Les répétitions ne sont pas cumulées.

**Un contrôle supplémentaire du délai hôte** a été ajouté après un deuxième arrêt à l’admission. Le [test du chronomètre](tests/test_watch_deadline.py) impose une limite de 100 ms à une boucle infinie AArch64 puis vérifie que le même moteur peut exécuter une nouvelle entrée. La limite des essais Mu reste la durée demandée plus 50 s par lancement du moteur primaire. Le délai global de secours de 75 s en plus de la durée demandée reste actif.

Utiliser la [construction du profil minuteur](BUILD.md#surveillance-du-cpu-0-et-gel-complet) avec les mêmes quatre paramètres que pour les [retraits simultanés](#timer-multi). Lancer les essais séparément des autres charges.

~~~sh
. scripts/env.sh
export OB_UC_EL2=timer OB_LOAD_REST_MS=250
python3 -B tests/test_watch_deadline.py
python3 -u -B tests/test_timer_watch.py sequence 11,2,5 18 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_timer_watch.py freeze 5 11 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_timer_watch.py thaw 11 13 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_timer_watch.py overlap 11,2,5 16 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_primary_watch.py brief 12 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_primary_watch.py resume 12 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_primary_watch.py absent 20 "$ref" "$mu" "$fd" "$acpi"
~~~

Le [test des secondaires](tests/test_timer_watch.py) distingue quatre nouveaux parcours.

- `sequence` attend la confirmation OFF avant de provoquer la panne suivante. Prévoir au minimum 6 s plus 4 s par cible, avec au moins deux cibles.
- `freeze` immobilise une cible unique en EL1. Sa page doit rester intacte et son affinité ON. Mu doit signaler le retrait non confirmé.
- `thaw` laisse cette cible revenir en EL2 après expiration. Aucun nouveau calcul ni acquittement invité ne doit avoir lieu sur la cible. Durée minimale de 12 s.
- `overlap` attend l’expiration de la première demande avant de couper le réarmement des autres cibles. Le premier cœur ne revient qu’après confirmation de tous les autres retraits. Durée minimale de 16 s.

Le [test du primaire](tests/test_primary_watch.py) accepte de 11 à 600 s de charge. La suspension de 0,6 s en mode `brief` doit rester sans alerte. Celle de 5 s en mode `resume` doit produire onze alertes puis onze observations de reprise. Le mode `absent` conserve le gel jusqu’au terme de la charge. Le banc exige onze sommes finales exactes, la progression des PPI 17, une page primaire intacte et l’absence de retour au shell. Le [rapport de mesures](audit/watch-primary.md) distingue la durée de charge de la durée réelle du gel.

<a name="timer-multi"></a>

## Retraits simultanés et retour tardif en EL2 · 23 décembre 2026

**63 contrôles ciblés réussis** avec les [58 cas précédents](#timer-watch) et cinq scénarios supplémentaires. Les deux charges témoins de retrait individuel ont été rejouées sur dix secondes chacune. Le décompte total comprend 46 contrôles unitaires et 17 démarrages de Mu. Il exclut les répétitions et les vérifications des arguments invalides.

Le [banc de charge](tests/test_timer_watch.py) utilise le même [profil de construction](BUILD.md#surveillance-du-réarmement-par-mu) et les mêmes paramètres que la [campagne sur un seul cœur](#timer-watch). Lancer les commandes séparément des autres charges.

~~~sh
. scripts/env.sh
export OB_UC_EL2=timer OB_LOAD_REST_MS=250
python3 -u -B tests/test_timer_watch.py stall 2,5,11 12 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_timer_watch.py late 11 15 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_timer_watch.py late 2,5,11 20 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_timer_watch.py withhold 2,5,11 12 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_timer_watch.py stall 1,2,3,4,5,6,7,8,9,10,11 12 "$ref" "$mu" "$fd" "$acpi"
~~~

Chaque CPU invité de 1 à 11 peut figurer une fois dans la liste. Le dernier est la cible spéciale des modes `late` et `withhold`. Le mode `late` demande au moins 12 s de charge pour observer l’expiration, attendre un intervalle complet et contrôler la progression après confirmation. La durée maximale est de 600 s.

Le banc exige que toutes les demandes soient en attente en même temps et que chaque cible soit encore déclarée ON avant la première livraison. En mode `late`, les autres retraits doivent être confirmés avant le retour de la cible retardée. En mode `withhold`, cette dernière reste en attente d’arrêt, sans invalider les autres confirmations. Les mesures par cœur, les masques, la mémoire réservée et les sommes sont contrôlés jusqu’au retour au shell. Voir le [rapport détaillé](audit/timer-multi.md).

<a name="timer-watch"></a>

## Perte du signal et retrait pendant la charge · 23 décembre 2026

**58 contrôles ciblés réussis** en comptant chaque cas une fois. Les 46 tests unitaires couvrent les 9 contrôles locaux, 6 de hv_init, 10 des secondaires, 14 de PSCI et 7 de retrait. Les 12 démarrages de Mu comprennent les [cinq scénarios du minuteur](#hv-timer), l’arrêt d’un secondaire silencieux, les charges témoins avec et sans minuteurs et les quatre essais ci-dessous.

Le [test](tests/test_timer_watch.py) démarre les onze secondaires avec Mu et m1n1. Utiliser les mêmes quatre paramètres que pour la [charge sans panne](#psci-timer). Reconstruire le moteur local comme indiqué dans [BUILD](BUILD.md#surveillance-du-réarmement-par-mu), puis exécuter les essais un à un.

~~~sh
. scripts/env.sh
export OB_UC_EL2=timer OB_LOAD_REST_MS=250
python3 -u -B tests/test_timer_watch.py loss 8 12 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_timer_watch.py stall 11 30 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_timer_watch.py stall 2 12 "$ref" "$mu" "$fd" "$acpi"
python3 -u -B tests/test_timer_watch.py withhold 5 10 "$ref" "$mu" "$fd" "$acpi"
~~~

Le premier nombre est le CPU invité (1 à 11), le second la durée minimale de charge en secondes (8 à 600). Le banc injecte une faute après deux intervalles de progression. Dans `scripts/test-lab.sh`, fournir `OB_MU_TIMER_WATCH` et `OB_MU_UART` pour enchaîner les trois modes sur une même cible. `OB_WATCH_CPU` et `OB_WATCH_SECONDS` valent 11 et 10 par défaut.

- **loss** supprime une assertion FIQ. La première FIQ reçue doit conserver la même échéance CNTP. Le contrôle de monotonie refuse une seconde livraison de cette échéance. Les douze calculs doivent être exacts.
- **stall** interrompt le réarmement après EOIR. La sonde doit identifier la cible, demander un seul arrêt et obtenir OFF. Au moins trois mesures après confirmation, onze sommes exactes, la page retirée intacte et le retour au shell sont exigés.
- **withhold** retient le signal d’arrêt après la même panne. La sonde doit constater que la cible reste ON et signaler un délai dépassé. La cible continue à calculer sans minuteur. Les onze autres conservent leurs interruptions.

Le [rapport de panne](audit/timer-watch.md) donne les résultats par essai et précise les limites de la simulation.

<a name="psci-timer"></a>

## Démarrage PSCI et interruptions périodiques en charge · 23 décembre 2026

**158 contrôles ciblés réussis.** La régression reprend les [125 contrôles du profil minuteur](#hv-timer), 14 contrôles PSCI, 10 des secondaires, 7 de retrait et deux charges courtes. L’ancienne charge et le parcours avec minuteurs ont rendu la main au shell. La mesure de trois minutes a été lancée à part pour limiter les interférences.

Le [test combiné](tests/test_psci_timer.py) réutilise la [construction du profil minuteur](BUILD.md#hv-timer-build). Relancer la construction du moteur `--timer` pour mettre à jour la boucle TCG, même si le dossier existe déjà. Renseigner la référence m1n1, l’arbre Mu assemblé, le FD UART et le dossier ACPI du profil t6040-lab. Lancer les deux commandes de test séparément des autres campagnes.

```sh
. scripts/env.sh
sh scripts/build-emulator.sh --timer
OB_UC_EL2=timer python3 -B tests/test_psci_timer.py 5 "$ref" "$mu" "$fd" "$acpi"
OB_UC_EL2=timer OB_LOAD_REST_MS=250 python3 -u -B tests/test_psci_timer.py 180 "$ref" "$mu" "$fd" "$acpi"
```

Le test accepte de 1 à 600 secondes. Le pilote de Mu traite le PPI 17 dès la boucle d’admission. Les onze secondaires exécutent les commandes SMP, entrent en EL1 et programment un minuteur local. Les interruptions du primaire déclenchent les mesures après le premier lot de chaque cœur. À chaque intervalle, le compteur de calcul et celui des interruptions doivent tous les deux augmenter sur chaque CPU. Le test vérifie les acquittements, les douze sommes, les états PSCI, les tables ACPI et le retour au shell.

Le [rapport de charge](audit/psci-timer.md) détaille les 180 intervalles observés en 181,00 s et la limite du modèle des minuteurs. Les pauses de 250 ms concernent les onze secondaires. Dans `scripts/test-lab.sh`, fournir `OB_MU_PSCI_TIMER` et `OB_MU_UART`. La durée par défaut est de cinq secondes, réglable via `OB_LOAD_SECONDS`.

<a name="hv-timer"></a>

## Minuteur autonome depuis hv_init · 23 décembre 2026

**125 contrôles ciblés réussis.** La campagne reprend les [120 contrôles précédents](#hv-irq) et ajoute cinq démarrages avec [le profil minuteur](BUILD.md#hv-timer-build). Les répétitions ne sont pas cumulées.

| Scénario | Résultat vérifié |
|---|---|
| ConIn | Mu lit les 26 octets sur l’UART, exécute OBPROBE.EFI et revient au shell. Chaque échéance donne un seul couple IAR et EOIR. |
| Deux échéances | Le moteur suit le compteur dès hv_start. Mu reçoit deux PPI 17 successifs et avance chaque échéance. Le SPI absent expire comme prévu. |
| Douze cœurs | Chaque cœur attend avec le PPI 17 dans sa liste. Le primaire attend aussi avec le SPI 89. Après libération de la barrière, douze PPI et un SPI sont acquittés. |
| Douze cœurs avec délai | Mu fixe le seuil à 0x80. Le primaire ne reçoit rien avant le retour à 0xff. Les treize acquittements sont ensuite observés et les onze seuils secondaires restent indépendants. |
| Aucun événement | Aucune FIQ, IRQ, lecture AIC ou lecture IAR. La sonde signale le délai expiré puis revient au shell. |

Un premier passage a réussi les cinq scénarios. Lors d’une répétition différée, les onze secondaires ont attendu le primaire en vain. Le banc prépare maintenant les moteurs avant le démarrage de Mu. Il synchronise les douze départs après la préparation des sources, puis les douze lectures IAR. Les deux contrôles conservent le même délai de cinq secondes. Six répétitions consécutives du scénario différé ont réussi après ce changement.

Le [test](tests/test_hv_timer.py) vérifie ACPI, les douze piles, les registres de liste et le retour de Mu. La barrière expire après cinq secondes et chaque démarrage est borné à une minute. Les [limites du banc](audit/interrupts.md#hv-timer) incluent des secondaires déjà admis. Ces essais ne mesurent ni la latence matérielle ni l’endurance.

```sh
. scripts/env.sh
OB_UC_EL2=timer python3 -B tests/test_hv_timer.py "$ref" "$mu" "$fd" "$acpi"
```

Utiliser la référence m1n1 construite avec `OB_HV_TIMER=1`, l’arbre Mu assemblé, le FD UART et le dossier ACPI t6040-lab. Dans `scripts/test-lab.sh`, fournir cette référence via `OB_MU_HV_TIMER` et le FD via `OB_MU_UART`.

<a name="hv-irq"></a>

## Livraison autonome depuis hv_start · 23 décembre 2026

**120 contrôles ciblés réussis.** La campagne reprend les [82 contrôles du relais](#aic-relay), 11 contrôles des traductions de second niveau, 18 du démarrage et 6 de hv_init. Les trois essais supplémentaires utilisent chacun une instance Unicorn neuve pour le trajet complet de hv_start au retour au shell après exécution du script EFI.

| Scénario | Ce que le test vérifie |
|---|---|
| Livraison immédiate | Une IRQ physique simulée entre en EL2. m1n1 lève VI. Le CPU entre en EL1h. Mu lit 89, exécute une fois le gestionnaire et émet EOIR. |
| Seuil fermé puis rouvert | Mu sélectionne 0x80, égal à la priorité du SPI. Le registre de liste reste en attente et VI reste bas. Mu rétablit 0xff. Une seule IRQ entre en EL1h. |
| Aucune source | La sonde active puis désactive le SPI, sans lecture AIC ni IAR/EOIR. Le shell signale l’expiration EFI attendue. |

Le [test](tests/test_hv_irq.py) vérifie aussi le retour au shell, les tables ACPI, les douze réservations de pile, la libération des registres de liste et l’intégrité du code m1n1. Le témoin à deux machines est exécuté à part. Ni la suite intégrale ni la charge longue ne sont incluses.

Après [construction](BUILD.md#hv-irq-build), renseigner le dossier de référence m1n1, l’arbre Mu assemblé, le FD UART et le répertoire des tables ACPI du profil t6040-lab.

```sh
. scripts/env.sh
OB_UC_EL2=irq python3 -B tests/test_hv_irq.py "$ref" "$mu" "$fd" "$acpi"
```

Dans scripts/test-lab.sh, OB_MU_HV_IRQ désigne la référence m1n1 de ce profil. OB_MU_UART et ses prérequis habituels restent nécessaires. Le [détail technique](audit/interrupts.md#hv-irq) précise les éléments simulés.

<a name="aic-relay"></a>

## Relais m1n1 vers Mu · 23 décembre 2026

**82 contrôles ciblés réussis.** Cette campagne reprend 71 contrôles et ajoute les 11 essais du relais. Le total de 123 ci-dessous correspond à une autre sélection. Les campagnes se recoupent.

| Groupe | Nombre | Résultat |
|---|---:|---|
| Régressions | 71 | 9 contrôles locaux, 5 amont IRQ, 22 ARM64, 14 de quarantaine mixte et 21 de concurrence PSCI sur le profil inflight. |
| [m1n1 en EL2](tests/test_aic_controller.py) | 9 | Liaison, collision de numéros, priorité, saturation, ordre des EOIR, doublon, IPI différée, cible retirée, quarantaine. |
| [Mu complet](tests/test_mu_relay.py) | 2 | Une activation et une désactivation du SPI dans chaque essai. Avec IRQ, un seul couple IAR/EOIR pour 89. Sans IRQ, expiration EFI attendue. Retour au shell dans les deux cas. |

Après [compilation du profil](BUILD.md#relay-build), remplacer les trois variables par le dossier de référence, l’arbre Mu assemblé et le FD de laboratoire UART. Les tests vérifient les empreintes des images avant exécution.

```sh
. scripts/env.sh
OB_UC_EL2=1 python3 -B tests/test_aic_controller.py "$ref" -v
OB_UC_EL2=1 python3 -B tests/test_mu_relay.py "$ref" "$mu" "$fd"
```

Dans scripts/test-lab.sh, OB_MU_AIC_RELAY sélectionne le répertoire du nouveau profil. OB_MU_UART active aussi les deux essais Mu avec les prérequis habituels. Le [banc](audit/interrupts.md#mu-relay) reste assisté. La charge longue et la suite intégrale ne font pas partie de cette sélection.

<a name="rv-mixed"></a>

## Rendez-vous pendant le calcul et relais logiciel · 23 décembre 2026

**123 scénarios ciblés réussis, dont 11 nouveaux.** La campagne conserve les 87 scénarios précédents. Elle ajoute 22 essais ARM64, 5 essais amont sur les interruptions, les deux témoins de charge et sept scénarios spécifiques au rendez-vous mixte. Les tests répétés sur plusieurs profils et les variantes de durée sont comptés une seule fois.

| Nouveaux scénarios | Vérifications |
|---|---|
| 6 cas EL2 | Le groupe mixte entre en quarantaine. Le banc intercepte le diagnostic de panique prévu si tous les absents sont actifs, si le CPU est inconnu, en préparation ou non démarré, ou si un bit du masque est hors plage. |
| 1 charge avec Mu | Après 180,15 s de progression, le banc suspend les CPU 9 à 11 et les identifie à 181,19 s. Les CPU 9 et 11 passent en STOP_REQUESTED. Le CPU 10 reste COMMITTED. Les douze pages et les onze contextes restent identiques après les trois FIQ. |
| 4 cas de relais | Douze cibles, interruption retardée, entrées invalides, puis un parcours avec saturation des registres de liste et vérification de la fin d’interruption. |

La charge longue est exécutée séparément de la campagne courte. Le [scénario mixte](audit/rv-mixed.md) termine en quarantaine. Le témoin sans panne vérifie les calculs et le retour au shell. Le [relais logiciel](audit/interrupts.md) s’exécute dans le banc isolé ARM64. Le profil de référence de ce test est t6040-lab. La suite intégrale et les essais physiques ne font pas partie de cette campagne.

Après [construction](BUILD.md), adapter les chemins au banc. La suite générale accepte OB_MU_RV_MIXED et utilise OB_MU_HALT pour activer le démarrage Mu. Par défaut, la durée de charge mixte est de cinq secondes. Pour reproduire la charge prolongée, exécuter le dernier test seul.

```sh
(
    set -e
    . scripts/env.sh
    ref=build/ref.HLjM0d
    acpi=build/t6040-acpi.MUc8Xk
    python3 -B tests/test_upstream_irq.py
    python3 -B tests/test_arm64.py build/ref.Kk25Pv "$acpi"
    OB_UC_EL2=1 python3 -B tests/test_rv_quarantine.py "$ref" --mixed -v
    OB_UC_EL2=1 OB_LOAD_REST_MS=250 python3 -B tests/test_mu_mixed.py 180 "$ref" build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd "$acpi"
)
```

<a name="psci-inflight"></a>

## Commandes en cours et FIQ désordonnées · 23 décembre 2026

**87 scénarios ciblés réussis, dont 6 nouveaux.** La campagne reprend les [81 contrôles précédents](#psci-parallel). Le nouveau profil exécute aussi 16 contrôles communs, comptés une seule fois dans le total. La suite intégrale et la charge longue sont distinctes.

- Quatre essais couvrent les expirations avant et après l’arbitrage d’entrée de la MMU et de hv_init_secondary.
- Un essai reprend quatre secondaires en ordre inverse puis vérifie la disponibilité du CPU 2.
- Un démarrage Mu vérifie trois absents, une relance par cible et trois FIQ tardives. Les [limites du banc](audit/psci-inflight.md) précisent les interventions de l’émulateur.

Après [construction](BUILD.md), adapter les chemins au banc. La suite générale accepte aussi OB_MU_PSCI_INFLIGHT et utilise OB_MU_HALT pour activer le démarrage Mu.

```sh
(
    set -e
    . scripts/env.sh
    export OB_UC_EL2=1
    ref=build/ref.nCJK9D
    python3 -B tests/psci_overlap.py "$ref" --inflight -v
    python3 -B tests/test_mu_combined.py inflight "$ref" build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.MUc8Xk
)
```

<a name="psci-parallel"></a>

## Appels PSCI simultanés et IPI retardées · 23 décembre 2026

La nouvelle campagne ciblée compte **81 contrôles réussis**, dont **17 nouveaux**. Elle couvre 62 tests existants, les deux démarrages de contrôle `switch` et `quarantine`, puis les 17 cas ci-dessous. La suite intégrale précédente n’a pas été relancée. Les répétitions ne sont pas cumulées.

| Contrôles nouveaux | Vérification |
|---|---|
| 1 test C natif | 32 séries de 11 demandeurs sur la même cible. Un succès, dix ON_PENDING et aucune réécriture du contexte à chaque série. |
| 6 essais EL2 de réservation | Lecture OFF périmée, phase PREPARE, expiration avant reprise, adresse invalide, même cible et cibles distinctes. |
| 4 essais EL2 de quarantaine | Interruption après la réservation et pendant les trois étapes de lancement. Aucune commande suivante envoyée après détection. |
| 5 essais EL2 de réception tardive | Retard avant acquittement de la MMU, de l’initialisation ou de l’entrée. Retard après acquittement de la MMU ou de l’initialisation. |
| 1 démarrage Mu | 55 SMC de la sonde, puis 10 SMC concurrents injectés par le banc via EL1. Le CPU 11 rejoint WFE après la FIQ retardée. |

Après [compilation](BUILD.md), adapter les chemins locaux. Pour étendre la suite générale, ajouter `OB_MU_PSCI_PARALLEL` avec le dossier de référence et conserver `OB_MU_HALT` pour le démarrage complet. Les [limites du modèle](audit/psci-parallel.md) précisent les synchronisations et les interruptions simulées.

```sh
(
    set -e
    . scripts/env.sh
    export OB_UC_EL2=1
    ref=build/ref.UQFPH7
    python3 -B tests/psci_overlap.py "$ref" -v
    python3 -B tests/test_mu_combined.py parallel "$ref" build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.MUc8Xk
)
```

<a name="mu-rendezvous"></a>

## Démarrages de Mu et quarantaine · 23 décembre 2026

La passe principale a couvert les 282 contrôles témoins, 15 essais C hôtes, 7 contrôles EL2 et 5 démarrages supplémentaires. Elle compte 266 tests unitaires ou d’intégration, 9 scénarios QEMU, 33 démarrages de Mu et un contre-test de blocage. Sur le témoin t6040-halt, les douze moteurs ont terminé 72 171 520 itérations en 5,28 s. Le contre-test a identifié le seul CPU 11 figé à 2,04 s. La charge longue n’a pas été relancée.

| Profil et scénario | Résultat dans Unicorn |
|---|---|
| Rendez-vous, normal | 50 SMC. Onze secondaires démarrent et le primaire progresse. |
| Rendez-vous, publishing et silent | 53 SMC par scénario. Le CPU 11 passe de ON_PENDING ou ON à OFF après son propre retrait. |
| Rendez-vous, unconfirmed | 55 SMC. Quatre réponses ON et retour au shell sans confirmation d’arrêt. |
| Rendez-vous, switch | 55 SMC. Commutation refusée après une seule relance du CPU 11. Le shell reprend. |
| Quarantaine, neuf essais directs | Les deux appels obligatoires du proxy, deux absents, arrivée tardive à l’entrée et au retour, mélange d’états, verrou récursif, CPU épinglé et commutation facultative. |
| Quarantaine après Mu | Le shell revient avant l’injection. Onze moteurs atteignent WFE et le bit du CPU 11 reste réservé. |

Les [deux constructions](BUILD.md) ont des empreintes différentes. Trois contrôles négatifs hors décompte ont rejeté les mauvaises images avant création de la VM. Pour reproduire les essais ciblés dans des processus séparés, adapter les chemins au SSD local.

```sh
(
    set -e
    . scripts/env.sh
    export OB_UC_EL2=1
    set -- build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.MUc8Xk
    for mode in normal publishing silent unconfirmed switch; do
        python3 -B tests/test_mu_combined.py "$mode" build/ref.QiGqou "$@"
        sleep 2
    done
    python3 -B tests/test_rv_quarantine.py build/ref.KOyU1g -v
    python3 -B tests/test_mu_combined.py quarantine build/ref.KOyU1g "$@"
)
```

Pour étendre la [suite témoin](#halt-mu), exporter `OB_MU_RENDEZVOUS=build/ref.QiGqou` et `OB_MU_QUARANTINE=build/ref.KOyU1g` avant son lancement. Le script ajoute les démarrages complets si `OB_MU_HALT` est également fourni. Le [rapport](audit/hv-rendezvous.md) distingue les événements injectés des instructions exécutées.

## Rendez-vous du débogueur · 23 décembre 2026

Les 15 contrôles C hôtes et les 7 essais EL2 du [correctif](audit/hv-rendezvous.md) sont indépendants des 282 contrôles du banc Mu. Depuis la racine, utiliser la variante Unicorn EL2 et le répertoire indiqué par [la construction](BUILD.md).

```sh
(
    set -e
    . scripts/env.sh
    ref=build/ref.QiGqou
    python3 -B tests/test_rendezvous.py -v
    OB_UC_EL2=1 python3 -B tests/test_rendezvous_el2.py "$ref" -v
)
```

Pour ajouter ces 22 contrôles à la suite générale, exporter `OB_MU_RENDEZVOUS` avec le chemin du répertoire de référence corrigé avant de lancer `scripts/test-lab.sh`. Le test hôte contrôle cinq empreintes et compile les fonctions corrigées. Le test ARM64 vérifie l’empreinte de m1n1.bin. Une panique attendue est interceptée à l’entrée de hv_do_panic. Le cas de relance simule le transport des IPI puis exécute le retrait de la cible dans le binaire. Les cas FIQ exécutent le contrôle final et les deux branches de retour.

## Tests du 21 décembre 2026

`sh scripts/test.sh` reconstruit les objets puis lance neuf tests réussis.

- C via ctypes sur macOS, cinq tests : profil réel enregistré, ordre inversé, variantes incompatibles, pointeur nul, adresses invalides ou dupliquées.
- Comparaison de trois dépôts Git synthétiques, un test avec fichiers différents, identiques et absents.
- Gitlinks synthétiques, trois tests couvrant conformité, origine différente et révision différente.

Le test de profil vérifie une correspondance exacte avec la machine de laboratoire. Il ne valide aucun accès matériel. Les objets COFF et ELF ne sont pas exécutés. Aucun test QEMU, Windows, EL2 ou UEFI. Les identifiants Git générés pendant les tests sont artificiels.

Après récupération, neuf tests relancés avec succès. Contrôle réel des deux gitlinks réussi en plus des tests synthétiques. Compilations croisées et limites consignées dans audit/local.md.

## 22 décembre 2026

Huit contrôles SHA-256 réussis et neuf tests hôte réussis. Deux répertoires neufs ont produit deux ELF AArch64 chacun et les mêmes m1n1.bin et m1n1.macho, comparés par cmp. Les empreintes de audit/reference.sha256 sont locales. Aucun test de démarrage.

## Première adaptation T6040

Neuf tests précédents et quatre tests supplémentaires dans tests/test_contract.py réussis. Les derniers lisent les sources épinglées, rejettent notamment 12 CPU dans le profil J313, les collisions mémoire, les MPIDR dupliqués et une base GICR incohérente. Contrôles statiques supplémentaires sur les trois rôles et les deux profils CPU. Deux constructions T6040 dans ref.Kk25Pv et ref.i1gRlX comparées avec cmp sur les formats BIN et Mach-O. Empreintes dans audit/t6040-lab.sha256 et audit/j313-release.sha256. Aucun test de démarrage.

## Tables compilées · 22 décembre

19 tests réussis au total, dont 6 dans tests/test_acpi.py avec les trois tables compilées. Essais de troncature GICR, UID incohérent, temporisateur erroné, taille nulle et table écourtée. Comparaison exacte des deux volumes madt.kfPDGn et madt.g3qBwk. Empreintes dans audit/acpi.sha256. Scripts Linux vérifiés syntaxiquement. Échec avant le démarrage de la VM, aucun résultat Stuart.

## Validation de la compilation UEFI J313 · 22 décembre 2026

Les 9 tests de scripts/test.sh et les 4 tests de tests/test_contract.py passent. Les 6 tests de tests/test_acpi.py ont été relancés sur les tables brutes extraites du firmware Linux, soit 19 tests réussis au total. Les contrôles du journal Stuart, du SHA-256 et des trois références brutes sont décrits dans [le rapport](audit/acpi.md). Le démarrage UEFI et le matériel T6040 restent hors de ce périmètre.

## Topologie J614sAP · 22 décembre 2026

26 tests hôte réussis dont sept tests de topologie. La bibliothèque C est compilée sur macOS et pour ELF AArch64. Le décodeur hv_vgic_redist_decode de 57541fa9 est exécuté sur l’hôte à 36 adresses valides et trois hors plage. Contrôles de correspondance des identifiants, des tables, d’une affinité altérée et des CPU absents. Les empreintes J313 restent inchangées. Aucun démarrage ni accès MMIO.

## PCIe J614sAP · 22 décembre 2026

Six contrôles supplémentaires portent sur les indices des ponts observés, les ponts absents, le filtrage des variantes, les tailles et nombres incohérents, le décodage du relevé et la comparaison avec NT et Asahi épinglés. Tous sont inclus dans scripts/test-lab.sh. Les tests utilisent des données enregistrées. Les deux sondes macOS ont également reproduit les fichiers de référence.

## Émulation ARM64 · 22 décembre 2026

Les 32 contrôles existants et sept essais Unicorn passent sur les deux compilations du prototype. Le banc reproduit les quatre erreurs d’indexation attendues, vérifie les douze conversions, le retour ambigu de smp_get_id, le rejet des affinités inconnues, le rôle initial, les redistribueurs et le sélecteur PCIe. Voir [la procédure](BUILD.md) et [les hypothèses](audit/topology.md). Les tests n’exécutent aucun firmware complet.

## Sélection SGI · 22 décembre 2026

43 tests au total avec la commande complète de BUILD.md. Les quatre nouveaux essais AArch64 couvrent 90 listes ciblées (trois clusters, quinze masques non vides et deux numéros d’interruption), les douze émetteurs en diffusion, les cœurs hors ligne et les entrées invalides ou sans destinataire. Les onze tests Unicorn ont aussi été exécutés avec la seconde compilation de m1n1.

## Interruptions · 22 décembre 2026

49 contrôles réussis, dont 17 en émulation sur chacune des deux compilations. Les six ajouts couvrent les destinations SPI des 12 vCPU, les écritures rejetées, l’enregistrement de routes, l’observation des écritures AIC, la fusion des SGI et l’ordre d’acquittement. Le CPU générique MAX d’Unicorn permet l’échange atomique LSE du binaire ARMv8.2-A, qui levait une exception avec le modèle par défaut. Ce choix ne simule pas la microarchitecture M4.

## PCIe et traduction mémoire · 22 décembre 2026

55 contrôles réussis. Six nouveaux essais couvrent les associations PCIe, les références absentes ou ambiguës, les doublons macOS et la comparaison des profils DART, SART et AIC avec le fork épinglé. Deux lectures indépendantes reproduisent le fichier filtré. Aucune opération DMA.

## Diagnostic UEFI · 22 décembre 2026

62 tests réussis au total. Les sept nouveaux essais vérifient le contenu du volume et six scénarios en émulation, dont les contrôles négatifs sur la MADT avec somme recalculée. La suite intégrale compte 39 contrôles locaux et 23 en émulation. Sans deuxième argument, 38 contrôles restent disponibles. Voir [le rapport](audit/efi-probe.md).

## Démarrage générique en VM · 22 décembre 2026

67 tests automatisés réussis, dont cinq nouveaux contrôles du volume FAT, des tailles et des séquences de résultats. L’option OB_QEMU=1 ajoute trois démarrages indépendants. Les scénarios complet, interrompu et témoin ont réussi, soit 70 contrôles au total. Les conditions de réussite et les limites sont décrites dans [le rapport QEMU](audit/qemu.md).

## Affinités invitées · 22 décembre 2026

Sept nouveaux tests de tests/test_affinity.py utilisent la MADT expérimentale compilée. Ils vérifient les conversions, les entrées réordonnées, Aff3, les doublons, les cœurs hors ligne, les tables invalides et le rejet après une réinitialisation échouée. La suite comprend 74 tests et trois démarrages QEMU. Le scénario à 12 vCPU exige désormais le marqueur TRANSLATED.

## Services et démarrage multicœur · 22 décembre 2026

76 tests automatisés réussis, dont deux nouveaux tests des résultats des sondes UEFI. Cinq scénarios QEMU réussis avec OB_QEMU=1, soit 81 contrôles. Les trois démarrages EFI couvrent la publication et les services. Les deux essais autonomes PSCI contrôlent les réponses individuelles des douze vCPU et le cas négatif avec onze vCPU. Les tests de non-régression constatent l’absence de TCG2 et MP Services sur ce profil.

## Réutilisation et interruptions multicœurs · 22 décembre 2026

82 tests réussis, dont 59 locaux et 23 en émulation. Les six ajouts sont les deux tests C amont, trois simulations de réponses Git et le rapprochement du Device Tree Asahi avec les valeurs de la MADT. La suite sans second paramètre en exécute 58.

Avec OB_QEMU=1, six scénarios QEMU portent le total à 88 contrôles. Les trois essais PSCI ont également réussi trois fois de suite séparément. Le [protocole SGI](audit/qemu.md) précise les cinq tours du scénario nominal et le diagnostic exigé pour la faute volontaire. La vérification en ligne des onze références a réussi séparément. Elle ne participe pas au décompte.

## Vecteur IRQ, ordre et réactivation · 22 décembre 2026

93 contrôles réussis avec OB_QEMU=1, soit 62 locaux, 24 en émulation Unicorn et 7 scénarios QEMU. La suite à un argument en exécute 61. Les cinq ajouts au total précédent sont les tests C hv_sgi_target et hv_vgic_diag sur deux révisions pour ce dernier, un contrôle ARM64 des listes vides et plages sans destination, et le témoin QEMU d’inversion des priorités.

Les quatre scénarios multicœurs ont réussi dix fois de suite avant la suite complète. Les répétitions ne sont pas ajoutées au total. L’essai nominal exige les cinq tours par interrogation puis les trois tours [par vecteur IRQ](audit/qemu.md). Le nouveau témoin doit observer 3, 4, 4 au lieu de 4, 4, 3. Les douze références Git ont été vérifiées en ligne séparément.

## Exécution du firmware Mu · 22 décembre 2026

101 contrôles réussis avec OB_MU_FD et OB_QEMU activés. La suite comprend 92 tests unitaires ou d'intégration, 7 scénarios QEMU et 2 démarrages Mu sous Unicorn. La sonde rejette le J313 à huit entrées comme attendu, puis accepte les douze GICC. Les sorties écran et série montrent que le shell a lancé startup.nsh et OBPROBE.EFI. La tentative de saisie par UART ne fonctionne pas encore. Le [rapport](audit/mu-boot.md) précise les limites de chaque mesure.

## Réservations de PrePi et profil recompilé · 22 décembre 2026

109 contrôles réussis avec OB_MU_FD, OB_MU_SOURCE et OB_QEMU. Le total comprend 99 tests unitaires ou d’intégration, sept scénarios QEMU et trois démarrages Mu. Les 97 validations PE/COFF du compilateur restent hors total.

Les sept nouveaux tests couvrent les empreintes des sources, le refus d’une entrée modifiée ou d’une destination existante, les compteurs et noms ADT, les trois clusters ASL, les bornes de la liste HOB, les réservations manquantes et les recouvrements. Le troisième démarrage vérifie les douze réservations en mémoire. Le témoin à tables remplacées conserve huit réservations malgré le succès du diagnostic ACPI. Voir [le protocole](audit/mu-boot.md).

## Console UART · 22 décembre 2026

Compilation de la variante avec `bash scripts/mu-rebuild.sh --uart` réussie. Contrôle SHA-256 positif entre la VM et la copie locale. Les 112 contrôles passent avec les quatre options activées. Le total inclut 101 tests unitaires ou d’intégration, sept scénarios QEMU et quatre démarrages Mu. Le quatrième démarrage vérifie l’écho de la commande avant Entrée, le chargement de la sonde, la réponse ACPI unique et le retour à l’invite. Les trois répétitions isolées réussies ne sont pas ajoutées au total.

Depuis la racine du projet, avec l’environnement de référence déjà assemblé, exécuter le [test isolé](audit/mu-uart.md) puis la suite complète.

```sh
. scripts/env.sh
OB_QEMU=1 OB_MU_FD=build/linux.BGpRRr/J313_EFI.fd \
OB_MU_SOURCE=build/mu-profile.t1wnxj4c/J614s-lab.fd \
OB_MU_UART=build/mu-profile.x7xmff6l/J614s-lab.fd \
sh scripts/test-lab.sh build/mu.anrejl4x build/ref.Kk25Pv
```

## Transfert assisté m1n1 → Mu · 22 décembre 2026

Avec les deux répertoires de référence et les quatre variables de la commande précédente, le banc exécute aussi le [passage EL2 → EL1h](audit/mu-handoff.md). Le témoin de console directe reste indépendant. Pour reproduire seulement le transfert avec les répertoires locaux existants, exécuter les commandes suivantes à la racine.

```sh
. scripts/env.sh
python3 -B tests/test_mu_handoff.py build/ref.Kk25Pv build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd -v
python3 -B scripts/mu_handoff.py build/ref.Kk25Pv build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
```

Huit tests vérifient les structures C, les bornes calculées, les débordements et la destination nulle, les cinq variations de taille, le rejet du FD tronqué, le branchement de quarantaine, l’entrée EL1h avec un essai d’adresse ADT erronée et le rejet d’un pointeur X0 erroné. Le cinquième démarrage Mu passe par m1n1. La commande consomme 26 octets, puis la sonde réussit et l’invite réapparaît. Les tables actives et les douze réservations mémoire concordent.

Les 121 contrôles de la suite complète passent, dont 109 tests unitaires ou d’intégration, sept scénarios QEMU et cinq démarrages de Mu.

## Traduction mémoire de second niveau · 22 décembre 2026

Le [scénario de traduction](audit/mu-stage2.md) s’ajoute à celui du transfert assisté lorsque la référence m1n1 et OB_MU_UART sont fournies à la suite. Les contrôles unitaires nécessitent seulement la référence m1n1 et Unicorn. Pour reproduire ces essais dans les répertoires locaux existants, exécuter les commandes suivantes depuis la racine.

```sh
. scripts/env.sh
python3 -B tests/test_mu_stage2.py build/ref.Kk25Pv -v
python3 -B scripts/mu_stage2.py build/ref.Kk25Pv build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
```

Onze tests contrôlent la lecture et l’écriture avec ou sans traduction, les trois refus d’accès, le retrait d’une page avant le transfert, la subdivision d’un bloc, les bornes, les paramètres invalides, le journal m1n1 et le rejet d’un VTCR_EL2 incohérent. Le sixième démarrage Mu vérifie le transfert après déplacement de la première page ADT, la fenêtre basse, les réservations HOB, les tables ACPI, la commande série et le retour au shell.

Les 133 contrôles passent avec la configuration complète, soit 120 tests unitaires ou d’intégration, sept scénarios QEMU et six démarrages de Mu.

<a name="reprise-el2"></a>

## Reprise après une faute de second niveau · 22 décembre 2026

Le [scénario de reprise](audit/mu-retry.md) utilise une seconde construction d’Unicorn 2.1.4. Conserver la construction ordinaire pour les scénarios témoins. Les commandes suivantes utilisent les chemins du banc existant, le compilateur Clang et les outils LLVM extraits localement.

```sh
. scripts/env.sh
sh scripts/build-emulator.sh --el2
OB_UC_EL2=1 python3 -B tests/test_mu_retry.py build/ref.Kk25Pv -v
OB_UC_EL2=1 python3 -B scripts/mu_retry.py build/ref.Kk25Pv build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
OB_MU_RETRY=1 OB_QEMU=1 OB_MU_FD=build/linux.BGpRRr/J313_EFI.fd \
  OB_MU_SOURCE=build/mu-profile.t1wnxj4c/J614s-lab.fd \
  OB_MU_UART=build/mu-profile.x7xmff6l/J614s-lab.fd \
  sh scripts/test-lab.sh build/mu.anrejl4x build/ref.Kk25Pv
```

Sept essais exécutent des instructions invitées. Ils couvrent la lecture rejouée, une écriture, une autre page, un autre PC, un état de reprise déjà terminé, deux fautes successives et une page présente sans permission de lecture. Cinq essais appellent directement le gestionnaire avec des contextes construits pour vérifier ses refus face à une page déjà présente, une faute de parcours de table, un HPFAR incohérent, un autre opcode ou une origine EL0.

Le démarrage complet du scénario assisté suit neuf points entre la première lecture et l’instruction suivante. Le contrôle observe aussi la demande d’invalidation, compare le contexte invité avant et après ERET et vérifie le mot chargé. La commande UART consomme 26 octets. La sonde ACPI réussit une fois, puis le shell affiche de nouveau son invite. Les douze réservations HOB sont vérifiées dans la même exécution.

Avant l’ajout du changement de page, la suite complète réussissait avec 132 tests unitaires ou d’intégration, sept scénarios QEMU et sept démarrages Mu, soit 146 contrôles. Les onze tests du scénario de traduction ordinaire passent aussi sur la variante EL2 sans vecteur configuré. Cette répétition est exclue du total.

<a name="remap-el2"></a>

## Changement de traduction à chaud · 22 décembre 2026

Avec les prérequis de la [procédure EL2](#reprise-el2), la commande complète utilisant `OB_MU_RETRY=1` inclut désormais le [changement de page](audit/mu-remap.md). Pour isoler les contrôles de reprise et de changement de page, exécuter depuis la racine du dépôt les commandes suivantes.

```sh
. scripts/env.sh
OB_UC_EL2=1 python3 -B tests/test_mu_retry.py build/ref.Kk25Pv -v
OB_UC_EL2=1 python3 -B tests/test_mu_remap.py build/ref.Kk25Pv build/mu-profile.x7xmff6l/J614s-lab.fd -v
OB_UC_EL2=1 python3 -B scripts/mu_remap.py build/ref.Kk25Pv build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
```

- Les 19 premiers tests du gestionnaire comprennent les douze cas de reprise précédents et sept cas supplémentaires. Ces derniers vérifient les lectures et écritures, l’entrée absente au moment du TLBI, le témoin sans TLBI et quatre refus (bloc L2, lecture seule, mauvaise page d’origine et destination déjà directement accessible).
- Deux essais exécutent le firmware jusqu’au chargement du champ vidéo dans PrePi. Avec TLBI, X8 vaut 0x85f000000. Dans la copie témoin sans TLBI, X8 vaut 0x85f004000. Ces deux essais s’arrêtent avant le stockage de la valeur et sont inclus dans les tests d’intégration.
- Le huitième démarrage Mu exécute la séquence avec TLBI jusqu’au retour au shell après la sonde ACPI. Les deux copies des paramètres restent intactes.

La suite complète a réussi avec **156 contrôles**, soit 141 tests unitaires ou d’intégration, sept scénarios QEMU et huit démarrages Mu. Une exécution lancée avant la fin des modifications du script a été écartée. Le total provient de la relance complète avec le script final.

<a name="sync-el2"></a>

## Traitement des exceptions synchrones de m1n1 · 22 décembre 2026

Le [scénario hv_exc_sync](audit/mu-sync.md) s’ajoute à la [procédure EL2](#reprise-el2) lorsque `OB_MU_RETRY=1`. Pour rejouer uniquement les neuf tests supplémentaires et le neuvième démarrage dans l’environnement préparé, utiliser les commandes suivantes.

```sh
. scripts/env.sh
OB_UC_EL2=1 python3 -B tests/test_mu_retry.py build/ref.Kk25Pv -v SyncAbort
OB_UC_EL2=1 python3 -B scripts/mu_sync.py build/ref.Kk25Pv build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
```

Deux témoins vérifient le transfert de la faute de traduction au proxy et la répétition d’un défaut de permission. Cinq essais vérifient la reprise sous verrou et les quatre refus transmis au proxy (permission, écriture, autre page et reprise déjà consommée). Les deux derniers contrôlent le rejet d’un branchement inconnu et l’identifiant CPU lu par l’invité.

Le démarrage observe le contexte, le verrou, le masque CPU, les compteurs simulés, le changement de traduction et les deux ajustements de l’adresse de reprise. Après la reprise, la sonde ACPI répond une seule fois et le shell réaffiche son invite. Les essais négatifs s’arrêtent avant tout échange avec un débogueur externe.

La suite complète a réussi avec **166 contrôles**, soit 150 tests unitaires ou d’intégration, sept scénarios QEMU et neuf démarrages Mu. Après ajustement de la lecture du verrou aux tailles de ses champs (64 et 32 bits), les 28 tests du gestionnaire et le neuvième démarrage ont été relancés avec succès.

<a name="stop-el2"></a>

## Restauration et arrêt autonome du profil compilé · 22 décembre 2026

Préparer les images et le moteur de la [procédure EL2](#reprise-el2), puis construire le [profil séparé](audit/mu-stop.md). Remplacer `build/ref.SdBKqs` par le répertoire imprimé au début de la compilation. Conserver la référence ordinaire `build/ref.Kk25Pv` pour les témoins.

```sh
. scripts/env.sh
sh scripts/reference.sh t6040-stop
(cd build/ref.SdBKqs/m1n1_windows/build && shasum -a 256 -c ../../../../audit/t6040-stop.sha256)
OB_UC_EL2=1 python3 -B tests/test_mu_stop.py build/ref.SdBKqs build/mu-profile.x7xmff6l/J614s-lab.fd -v
OB_UC_EL2=1 python3 -B scripts/mu_stop.py build/ref.SdBKqs build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
OB_UC_EL2=1 python3 -B scripts/mu_recover.py build/ref.SdBKqs build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
OB_MU_STOP=build/ref.SdBKqs OB_MU_RETRY=1 OB_QEMU=1 \
  OB_MU_FD=build/linux.BGpRRr/J313_EFI.fd \
  OB_MU_SOURCE=build/mu-profile.t1wnxj4c/J614s-lab.fd \
  OB_MU_UART=build/mu-profile.x7xmff6l/J614s-lab.fd \
  sh scripts/test-lab.sh build/mu.anrejl4x build/ref.Kk25Pv
```

Les onze premiers tests couvrent un témoin désactivé, la lecture rejouée, le refus de permission pendant PrePi, une écriture, un autre PC, une autre page, une source incorrecte, une seconde faute et trois échecs de pagination. Les neuf arrêts contrôlent le verrou, les masques CPU, le chien de garde, la quarantaine et les deux voies de réentrée. Le dixième démarrage Mu vérifie le retour au shell après la sonde ACPI avec le code de m1n1 inchangé après relocalisation.

Neuf tests supplémentaires vérifient la restauration et ses limites. Ils couvrent deux échecs pendant la restauration, neuf combinaisons de pannes persistantes regroupées dans un test, la reprise après un échec transitoire, un défaut de permission en mode 2, une entrée invalide non nulle, la préservation d’une traduction inconnue, un contrôle final négatif et le rejet tardif de hv_handle_dabort. Le [onzième démarrage](scripts/mu_recover.py) provoque un échec transitoire de publication ADT et vérifie la reprise jusqu’à la seconde invite. Le binaire de la première version du profil ne correspond plus aux empreintes actuelles.

La suite complète a réussi avec **188 contrôles** répartis entre 170 tests unitaires ou d’intégration, sept scénarios QEMU et onze démarrages Mu. Les exécutions isolées des mêmes tests et les deux compilations comparées sont exclues de ce décompte.

<a name="start-el2"></a>

## Transfert depuis la première instruction de hv_start · 22 décembre 2026

La commande complète de la [procédure du profil compilé](#stop-el2) inclut désormais les [essais de démarrage](audit/mu-start.md). Reconstruire t6040-stop avec les nouvelles empreintes avant les essais. Pour isoler le nouveau scénario depuis la racine du dépôt, adapter les chemins au répertoire de compilation.

```sh
. scripts/env.sh
OB_UC_EL2=1 python3 -B tests/test_mu_start.py build/ref.SdBKqs build/mu-profile.x7xmff6l/J614s-lab.fd -v
OB_UC_EL2=1 python3 -B scripts/mu_start.py build/ref.SdBKqs build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
```

Trois essais positifs contrôlent le passage en EL1h malgré des valeurs sentinelles dans X21 et X22, le journal des quatorze opérations de traduction et la lecture des deux pages hôtes par un microprogramme ARM64. Huit essais négatifs couvrent un CPU de démarrage absent, le bit WFI manquant, une mauvaise sélection de puce, une taille tronquée, un échec de hv_map_hw, une affinité dupliquée, un masque invité déjà renseigné et des arguments incorrects. Dans le profil actuel, m1n1 traite les deux premiers cas et l’échec de hv_map_hw. Le banc détecte les cinq autres anomalies.

Le douzième démarrage de Mu vérifie le transfert après initialisation du vGIC, la reprise après une erreur de publication ADT injectée dans PrePi, le retour au shell après la sonde et l’intégrité de l’ADT hôte. À cette étape, la suite comptait **200 contrôles**, soit 181 tests unitaires ou d’intégration, sept scénarios QEMU et douze démarrages de Mu. Les relances ciblées sont exclues du total.

<a name="init-el2"></a>

## vGIC T6040, publication de l’ADT et hv_init · 22 décembre 2026

La [procédure complète](#stop-el2) inclut les [essais de hv_init](audit/mu-init.md). Deux constructions isolées du profil t6040-stop donnent les mêmes [empreintes](audit/t6040-stop.sha256). Pour tester uniquement cette étape, adapter les chemins aux répertoires créés localement.

```sh
. scripts/env.sh
OB_UC_EL2=1 python3 -B tests/test_mu_start.py build/ref.SdBKqs build/mu-profile.x7xmff6l/J614s-lab.fd -v
OB_UC_EL2=1 python3 -B tests/test_mu_init.py build/ref.SdBKqs build/mu-profile.x7xmff6l/J614s-lab.fd -v
OB_UC_EL2=1 python3 -B scripts/mu_init.py build/ref.SdBKqs build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
```

- Les [18 tests de démarrage](tests/test_mu_start.py) ajoutent aux onze cas précédents les emplacements hôtes discontinus, un bloc L2 complet, une taille nulle, un débordement de plage, une fausse réussite, une traduction partielle et un retour négatif malgré deux pages valides. L’ancien cas d’erreur force désormais un refus d’alignement dans hv_map_hw. Les six refus de publication atteignent WFE sans passer par hv_enter_guest.
- Les [6 tests d’initialisation](tests/test_mu_init.py) vérifient le passage en EL1h, trois refus (quarantaine, routes AGX G2 et disponibilité SMP), puis la détection d’une modification des délais ou de HCR_EL2.
- Le treizième démarrage vérifie les deux lectures ID assistées, la reprise de PrePi, le retour au shell après la sonde, les cinq tables ACPI et douze réservations CPU. Un seul cœur exécute Mu.

Avant l’intégration PSCI, la suite comptait **214 contrôles**, soit 194 tests unitaires ou d’intégration, sept scénarios QEMU et treize démarrages de Mu. Les compilations et les relances ciblées sont exclues de ce décompte.

<a name="psci-el2"></a>

## Initialisation et appels PSCI du profil J614s · 22 décembre 2026

Reconstruire t6040-stop et vérifier ses deux empreintes selon la [procédure complète](#stop-el2). Les anciennes images ne sont plus compatibles avec les positions de fonctions du banc. Pour une relance ciblée, adapter les chemins imprimés lors des compilations.

```sh
. scripts/env.sh
OB_UC_EL2=1 python3 -B tests/test_mu_psci.py build/ref.SdBKqs -v
OB_UC_EL2=1 python3 -B tests/test_mu_init.py build/ref.SdBKqs build/mu-profile.x7xmff6l/J614s-lab.fd -v
OB_UC_EL2=1 python3 -B scripts/mu_init.py build/ref.SdBKqs build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
```

Les [14 nouveaux tests](tests/test_mu_psci.py) se répartissent en deux groupes.

- Six refus de hv_init couvrent un emplacement absent, un identifiant hors limite, un indice logique dupliqué, une propriété reg incorrecte, une divergence de MPIDR et un échec d’allocation. Tous précèdent la configuration du vGIC.
- Huit essais du gestionnaire compilé vérifient les fonctions annoncées, les douze affinités, les cibles inconnues, un hôte indisponible, deux adresses invalides, la largeur SMC32, une entrée secondaire non demandée et les onze transferts SMC64 séquentiels. Ce dernier essai vérifie les réponses OFF, ON_PENDING et ON, la destination SMP, la pile EL2 et l’argument reçu par le microprogramme.

La [suite PSCI](audit/mu-psci.md) porte le total à **228 contrôles**, soit 208 tests unitaires ou d’intégration, sept scénarios QEMU et treize démarrages Mu. Les onze transferts forment un seul test. Le shell de Mu s’exécute encore sur un seul cœur.

<a name="secondary-el2"></a>

## Initialisation secondaire et attentes SMP

Utiliser la [procédure du profil compilé](#stop-el2) avec la même image t6040-stop, son ELF brut et le FD UART du banc. Remplacer les chemins par ceux de la construction locale. Les commandes ci-dessous partent de la racine du dépôt.

```sh
. scripts/env.sh
python3 -B scripts/upstream-status.py
OB_UC_EL2=1 python3 -B tests/test_mu_psci.py build/ref.SdBKqs -v
OB_UC_EL2=1 python3 -B tests/test_mu_secondary.py build/ref.SdBKqs build/mu-profile.x7xmff6l/J614s-lab.fd -v
```

Le [banc secondaire](tests/test_mu_secondary.py) lit les symboles de `m1n1-raw.elf` ligne par ligne et vérifie l’appel à `gxf_init` dans le binaire épinglé. Les six essais couvrent les onze passages successifs en EL1h, les réponses retardées, une fin de commande absente, la restauration du bit WFI, une racine VTTBR_EL2 nulle et la cadence du primaire appliquée au secondaire. Le banc détecte les deux dernières anomalies avant de reprendre le primaire.

La [suite complète](#stop-el2) a réussi avec **234 contrôles** dont 214 tests unitaires ou d’intégration, sept scénarios QEMU et treize démarrages de Mu. Les onze passages secondaires constituent un test. Les [attentes bornées](audit/mu-secondary.md) ne mesurent aucun délai physique. Les répétitions sur une autre compilation sont exclues du total.

<a name="smc-el2"></a>

## Appels SMC depuis la sonde EFI et attente du CPU 11

Préparer les images et les tables du [profil compilé](#stop-el2). Reconstruire la variante EL2 d’Unicorn, puis remplacer les répertoires par les sorties locales.

```sh
. scripts/env.sh
sh scripts/build-emulator.sh --el2
OB_UC_EL2=1 python3 -B tests/test_mu_secondary.py build/ref.SdBKqs build/mu-profile.x7xmff6l/J614s-lab.fd -v
OB_UC_EL2=1 python3 -B tests/test_mu_smc.py build/ref.SdBKqs build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
OB_UC_EL2=1 python3 -B tests/test_mu_smc.py build/ref.SdBKqs build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw --stalled
```

- Les dix essais secondaires incluent trois attentes interrompues par le banc et le témoin SMC #1. Un dépassement de 8 192 tours arrête l’émulation avec l’emplacement SMP et la phase. Les trois tests de panne attendent explicitement cette erreur.
- Les [deux démarrages Mu](audit/mu-smc.md) exigent les marqueurs série `OB_PSCI_READY` puis `OB_PSCI_PENDING`, une seule demande CPU_ON par démarrage et le retour au shell. Seul le second doit signaler `Time out`. Le test reprend alors le secondaire pour contrôler son écriture tardive.

La [suite complète](#stop-el2) a réussi avec **240 contrôles** dont 218 tests unitaires ou d’intégration, sept scénarios QEMU et quinze démarrages de Mu. Les 43 appels SMC et les répétitions sur la seconde construction ne sont pas ajoutés au total.

<a name="smp-recovery"></a>

## Récupération SMP et démarrages parallèles · 22 décembre 2026

Préparer les [images du témoin](#stop-el2), la [variante EL2 avec SMC](#smc-el2) et le [profil t6040-smp](BUILD.md). Les répertoires ci-dessous sont propres à cette exécution. Adapter chaque chemin à la construction locale.

```sh
. scripts/env.sh
(cd build/ref.EaYGwh/m1n1_windows/build && shasum -a 256 -c ../../../../audit/t6040-smp.sha256)
OB_MU_SMP=build/ref.EaYGwh OB_MU_STOP=build/ref.SdBKqs OB_MU_RETRY=1 OB_QEMU=1 OB_MU_FD=build/linux.BGpRRr/J313_EFI.fd OB_MU_SOURCE=build/mu-profile.t1wnxj4c/J614s-lab.fd OB_MU_UART=build/mu-profile.x7xmff6l/J614s-lab.fd sh scripts/test-lab.sh build/mu.anrejl4x build/ref.Kk25Pv
```

La [suite](scripts/test-lab.sh) réussit **249 contrôles** dont 223 tests unitaires ou d’intégration, neuf scénarios QEMU et dix-sept démarrages de Mu. Les répétitions ne sont pas cumulées.

- Les [cinq tests du profil](tests/test_mu_fence.py) couvrent les cinq points de panne, une boîte occupée, une entrée hors plage, le stationnement d’un secondaire tardif et cinq appels avec des piles EL2 distinctes. Unicorn alterne les contextes avant toute réponse.
- Les deux démarrages Mu avec `--recovery` donnent 36 appels SMC et `OB_PSCI_READY`, puis 37 appels et `OB_PSCI_PENDING` avec `--stalled`. Les deux retrouvent le shell. Le second contrôle ensuite l’écriture tardive. Les tests du profil et les deux démarrages réussissent aussi sur la seconde construction.
- Pour rejouer uniquement les deux scénarios multithreads, lancer `python3 -B scripts/qemu-parallel.py`. Dix répétitions ont donné `SMP FIVE_OK` puis `SMP FOUR_OK ONE_ISOLATED`. Le [détail du banc](audit/mu-smp-recovery.md) précise les opérations simulées et les validations restantes.

<a name="pending-mu"></a>

## Surveillance de ON_PENDING et entrées parallèles sous Mu · 22 décembre 2026

Pour la suite complète, reprendre la [commande du témoin](#smp-recovery) après avoir exporté `OB_MU_PENDING=build/ref.Ea4AUS`. Conserver OB_MU_SMP, OB_MU_STOP et toutes les autres variables. Adapter les répertoires aux [constructions locales](BUILD.md). Les contrôles ciblés se rejouent ainsi dans un sous-shell.

```sh
(
    set -e
    . scripts/env.sh
    export OB_UC_EL2=1
    ref=build/ref.Ea4AUS
    (cd "$ref/m1n1_windows/build" && shasum -a 256 -c ../../../../audit/t6040-pending.sha256)
    python3 -B tests/test_mu_pending.py "$ref" -v
    set -- "$ref" build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
    python3 -B tests/test_mu_parallel.py "$@"
    python3 -B tests/test_mu_parallel.py "$@" --late
)
```

- Les [six tests de délai](tests/test_mu_pending.py) vérifient le doublon et l’échéance exacte, le tick sans consultation, l’arrivée tardive sans tick, l’admission juste avant expiration, l’admission avant armement et le bouclage du compteur.
- Les [deux démarrages](tests/test_mu_parallel.py) vérifient 32 SMC chacun, les cinq états ON_PENDING, les entrées en parallèle sur des fils distincts et le retour au shell. Les marqueurs attendus sont `OB_MU_FIVE_OK` et `OB_MU_FOUR_OK_ONE_OFF`. Seul le second rend EFI_TIMEOUT et vérifie l’arrêt tardif du CPU 11 en EL2.
- Les deux scénarios ont réussi trois fois de suite sur la seconde construction après correction du [modèle de LDSETAL](audit/mu-pending.md). Le primaire est suspendu pendant la phase parallèle. L’horloge est pilotée par le banc.

La suite complète compte **257 contrôles** dont 229 tests unitaires ou d’intégration, neuf scénarios QEMU et dix-neuf démarrages de Mu. Les répétitions restent hors total.

<a name="active-mu"></a>

## Onze secondaires et primaire actif sous Mu · 22 décembre 2026

Pour la suite complète, reprendre la [commande du témoin SMP](#smp-recovery) en exportant au préalable `OB_MU_PENDING=build/ref.Ea4AUS` et `OB_MU_ACTIVE=build/ref.OKRFJU`. Conserver les autres profils et adapter chaque chemin aux [constructions locales](BUILD.md). Les essais ciblés se rejouent dans un sous-shell.

```sh
(
    set -e
    . scripts/env.sh
    export OB_UC_EL2=1
    ref=build/ref.OKRFJU
    (cd "$ref/m1n1_windows/build" && shasum -a 256 -c ../../../../audit/t6040-active.sha256)
    python3 -B tests/test_mu_admission.py "$ref" -v
    for mode in normal admitted publishing silent race; do
        python3 -B tests/test_mu_active.py "$mode" "$ref" build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
    done
)
```

- Les [huit contrôles directs](tests/test_mu_admission.py) vérifient l’expiration au retour du secondaire, deux échéances indépendantes dans hv_tick, un doublon, l’absence de retrait juste avant ERET et une admission avant l’armement du primaire. Trois essais font expirer onze cœurs, six cœurs alternés ou les quatre cœurs du deuxième groupe en un seul passage du minuteur. Chaque essai reprend ensuite les cœurs concernés dans l’ordre inverse.
- Les [cinq démarrages](tests/test_mu_active.py) exigent onze fils secondaires distincts et une progression du compteur du CPU 0 observée par chacun. Le cas normal renvoie OB_MU_ELEVEN_OK. Les trois blocages donnent OB_MU_TEN_ONE_OFF, OB_MU_TEN_ONE_PENDING et OB_MU_TEN_ONE_SILENT avec EFI_TIMEOUT. Le test reprend le CPU 11 après le retour au shell et vérifie le masque et sa page.
- Le scénario race vérifie la confirmation entre le résultat de la consultation et la lecture de la page. La sonde effectue 51 appels SMC, contre 50 pour chacun des quatre autres scénarios. Le [rapport](audit/mu-active.md) précise les états observés, le rôle de l’horloge simulée et les limites.

Le total de **270 contrôles** comprend 237 tests unitaires ou d’intégration, neuf scénarios QEMU et vingt-quatre démarrages de Mu. Les répétitions ne sont pas cumulées.

<a name="halt-mu"></a>

## Arrêt après autorisation et charge EL1h · 22 décembre 2026

Reprendre la [suite avec le primaire actif](#active-mu) en ajoutant `export OB_MU_HALT=build/ref.vprUmN` avant le lancement. Le script exige les profils témoins. Par défaut, la charge dure cinq secondes et chaque moteur secondaire attend 250 ms entre deux tranches de calcul. La durée de repos est configurable de 0 à 500 ms avec `OB_LOAD_REST_MS`. La mesure longue utilise `OB_LOAD_SECONDS=180` et `OB_LOAD_REST_MS=0`. Cette configuration sollicite fortement le processeur hôte et peut accélérer les ventilateurs. Pour la reproduire, lancer les contrôles ciblés ci-dessous en adaptant les chemins des constructions locales.

```sh
(
    set -e
    . scripts/env.sh
    export OB_UC_EL2=1
    ref=build/ref.vprUmN
    (cd "$ref/m1n1_windows/build" && shasum -a 256 -c ../../../../audit/t6040-halt.sha256)
    python3 -B tests/test_mu_retire.py "$ref" -v
    set -- "$ref" build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd build/t6040-acpi.EP8tSw
    for mode in publishing silent unconfirmed; do
        python3 -B tests/test_mu_halt.py "$mode" "$@"
    done
    OB_LOAD_REST_MS=0 python3 -B tests/test_mu_load.py 180 "$@"
    python3 -B tests/test_mu_stall.py "$@"
)
```

Les [sept tests directs](tests/test_mu_retire.py) incluent deux rendez-vous, avec et sans retour du secondaire. Le second s’arrête au diagnostic de panique. Les [trois démarrages en panne](tests/test_mu_halt.py) vérifient le masque, les pages, les affinités et le retour au shell. Le [quatrième démarrage](tests/test_mu_load.py) vérifie les calculs et la progression des douze moteurs. Le [rapport de charge](audit/mu-halt.md) détaille les mesures et la simulation des interruptions.

Au premier essai court, Unicorn a levé une exception à la sortie du calcul. Le banc arrête désormais chaque moteur secondaire par un point d’arrêt explicite sur WFE et vérifie l’instruction. La première suite de régression exécutée en même temps que la charge de trois minutes a dépassé le délai de cinq secondes dans le scénario témoin `admitted`. Le CPU 1 n’a pas observé le compteur du primaire avancer à temps. Lancer les deux campagnes séparément pour limiter les interférences de l’hôte.

Le 23 décembre, la suite complète a réussi en une passe avec les pauses de 250 ms et une consigne de cinq secondes. Le calcul à douze cœurs a duré 5,19 s. Le [contre-test](tests/test_mu_stall.py) a identifié le seul CPU 11 à 2,08 s depuis le début de la mesure. L’arrêt du banc à ce diagnostic est le résultat attendu. Le total de **282 contrôles** comprend 244 tests unitaires ou d’intégration, neuf scénarios QEMU, 28 démarrages Mu et cette contre-épreuve. La charge longue du 22 décembre et les répétitions sont exclues du décompte.
