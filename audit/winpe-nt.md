# Noyau Windows PE ARM64 en émulation

## Périmètre du 24 décembre 2026

Le [média de référence](winpe.md) reste local. Le moteur Unicorn 2.1.4 et le binaire m1n1 de ce profil sont distincts du profil multi utilisé pour les essais de Mu. Deux constructions de m1n1 donnent les mêmes empreintes pour `m1n1.bin` et `m1n1.macho`. Les [empreintes de m1n1](t6040-winpe.sha256) et le [protocole de test](../BUILD.md#winpe-nt-build) correspondent à cette variante.

Le chargeur et le noyau s’exécutent dans le même moteur AArch64 sur un seul CPU. Le disque GPT est un tableau d’octets en mémoire. Les contrôles portent sur l’empreinte du WIM, les points d’entrée de `winload.efi` et du noyau, ainsi que le retour de `ExitBootServices`. Les sondes utilisent des adresses relatives à la base constatée, propres à ce WIM. L’essai ne modifie aucune instruction de Windows.

## Diagnostic

| Observation | Modification du banc | Contrôle |
|---|---|---|
| Le CPU MAX annonce SVE mais l’accès à `ZCR_EL1` provoque une exception. | Autoriser SVE dans le CPTR_EL3 émulé si ID_AA64PFR0 le publie. | Le noyau rejoint l’initialisation de la HAL. |
| Arrêt `0x5C`, premier paramètre `0x200`. | Exposer un seul état de sécurité dans GICD_CTLR, décoder l’IPA à partir de HPFAR_EL2, reconnaître les sondes d’identification et les routes absentes. | `HalpGic3InitializeIoUnit` renvoie zéro. |
| Arrêt `0x5C`, premier paramètre `0x110` dans la séquence de démarrage de l’horloge. | GICR accepte les priorités sur un octet et les deux configurations fixes. CNTV rejoint CNTP sur la ligne FIQ du modèle, avec deux interruptions privées distinctes dans m1n1. | Échéance CNTV, acquittement de la PPI 18 et retour de `HalpTimerInitializeClock`. |
| Écriture hors RAM dans `MiZeroPhysicalPage`. | Couvrir la banque haute après le disque. Placer le stockage de la fenêtre basse au-delà de la RAM en identité pour éviter les alias. | Retour de la première mise à zéro observée après le démarrage du minuteur. |
| Arrêt `0x7E`, exception `0xC0000094` dans `GetBootSystemTime`. | Restaurer le calcul du décalage entre cycles et PMCCNTR dans Unicorn. Le code du minuteur de débordement reste désactivé. | L’essai suivant atteint `Phase1Initialization`. |
| Avec les 12 CPU activés dans la MADT, `HalpPowerPsciFatalErrorHandler` appelle `KeBugCheck2` avec `0xA0`, `0xBEEF`, `0x8003`, `0xC4000003` et `-3`. | Garder ce témoin avec `--all-cpus --continue`. Pour isoler le primaire, désactiver les onze autres entrées GICC dans la MADT de la VM avant `winload.efi`. | Contrôler les douze identifiants, les indicateurs initiaux et la somme ACPI avant et après. Le FD du SSD reste intact. |

## Mesures et limites

Dans le profil à douze CPU déclarés, les 1 089 accès MMIO avant le premier retour de mise à zéro ont tous repris à l’instruction suivante. L’essai prolongé après correction du PMU a traité 1 093 accès et trois acquittements de la PPI 18 avant l’arrêt PSCI. Le vecteur EL1 sur SP0 a observé notamment les syndromes `0x96000047` et `0x96000007`. Les tests isolés contrôlent aussi le retour après SVC, BRK, instruction indéfinie et faute de page avec réexécution.

## Progression en monocœur

Le mode `--phase1` observe le retour de `KeStartAllProcessors` dans `Phase1InitializationDiscard`. La sonde de retour est placée juste après le BL vérifié au RVA `0xaf2924`. L’entrée dans `IoInitSystem` et l’absence d’appel PSCI `CPU_ON` de 32 ou 64 bits sont requises. Le banc lit les identifiants SMC dans le contexte sauvegardé par m1n1.

Le premier diagnostic de 45 secondes s’est terminé dans `MiZeroPageCalibrateDpc`. Le suivant, limité à 130 secondes, a atteint le retour du calibrage et l’entrée dans `IopInitializeBootDrivers`. Il a compté 1 093 reprises MMIO, 4 appels PSCI VERSION, 22 appels FEATURES, 3 acquittements de la PPI 18 et un de la SGI 0. Le pic mémoire observé pour le processus était de 3 950 Mio.

Au terme du délai, la pile du CPU passait par `MiBackgroundZeroNodePages`, `MiBackgroundZeroLocalPages`, `MiTryZeroMemory` et `KeZeroPages`. Cette observation isolée ne permet pas de conclure à un blocage du pilote ou de l’horloge. Les prochaines mesures doivent vérifier le retour de l’initialisation des pilotes et le réarmement de CNTV avant de chercher le premier processus utilisateur.

Le banc ne fournit ni file de commandes ITS ni LPI. Il ne câble qu’un SPI vers le primaire. La configuration à un CPU conserve la description des douze emplacements dans la PPTT et la DSDT. L’essai monocœur vérifie la MADT active, rejoint `Phase1Initialization` et entre dans `IoInitSystem` après le retour de `KeStartAllProcessors`. Le résultat des tests PSCI sous Mu ne prouve pas l’admission des secondaires par NT. Il reste à observer le passage en mode utilisateur et à vérifier une commande avec une réponse propre à Windows. Le shell de Mu et une expiration du délai hôte ne valident pas ce critère.

## Réarmement de CNTV

Le premier modèle écrivait IMASK dans le même registre pour la FIQ de m1n1 et le minuteur de Windows. Au début de `IoInitSystem`, le seuil était dépassé et `CNTV_CTL` valait 7 après seulement trois acquittements. Le profil de laboratoire sans VHE distingue maintenant l’état de la ligne vers EL2 et le masque visible par EL1. Le gestionnaire EL2 peut acquitter un seuil échu sans modifier le masque de Windows. Une nouvelle consigne CVAL ou TVAL libère la ligne, tout en respectant le masque demandé par EL1.

Le test synthétique exécute les instructions MSR et MRS des deux côtés et vérifie que le réarmement par CVAL seul conserve ENABLE. Le profil émulé ne démontre pas que le même mécanisme existe sur le matériel Apple. La génération des sources Unicorn a été contrôlée à partir de l’archive intacte puis une deuxième fois sur les mêmes fichiers.

Après séparation du masque, l’essai instrumenté a atteint 2 071 acquittements de la PPI 18 et au moins dix entrées dans `IopInitializeBuiltinDriver`. Le seuil de surveillance de 4 Gio de mémoire résidente a ensuite arrêté le diagnostic (code 91). L’hypothèse d’un épuisement du quota initial de 3 000 interruptions, partagé avec le chargeur, justifie de mesurer la suite avec un quota distinct. Dès l’entrée dans le noyau, ce premier banc accordait au plus 256 interruptions par seconde de délai hôte, sous forme d’un quota global. Le minuteur du système invité détermine leur cadence.

Le mode `--drivers` mesure les retours dans `PnpInitializeBootStartDriver` au RVA `0xb0a260` immédiatement après l’appel à `IopInitializeBuiltinDriver`. Il vérifie W0, le nombre d’entrées et les réarmements de CNTV. Dix retours nuls ne démontrent ni dix pilotes distincts ni la fin de `IopInitializeBootDrivers`.

Le premier essai `--drivers` a mesuré 17 096 FIQ de CNTV et autant d’acquittements de la PPI 18. Le registre de contrôle valait 1 à la sortie et la nouvelle échéance était à venir. Les onze premiers retours contrôlés comprennent dix zéros et un `0xC000025E`. La [table NTSTATUS de Microsoft](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-erref/596a1078-e883-4972-9bbc-49e60bebca55) identifie ce dernier code comme `STATUS_PLUGPLAY_NO_DEVICE`. Windows a poursuivi le chargement après cet événement. Ce seul code ne permet pas de lui attribuer l’absence de console.

La répétition associe l’argument de nom du service à son retour par le pointeur de pile. La sonde lit un descripteur Unicode borné et ne conserve que le dernier composant. Dans l’ordre, `Wdf01000`, `PRM`, `acpiex`, `CNG`, `WindowsTrustedRT`, `WindowsTrustedRTProxy`, `ACPI`, `RAW` et `pcw` renvoient zéro. `sacdrv` renvoie `0xC000025E`, puis `vdrvroot` zéro. Les 17 383 interruptions virtuelles du minuteur ont toutes été acquittées. L’arrêt demandé intervient au retour de `vdrvroot`. Cette mesure ne vérifie pas la disponibilité de la console.

Une exécution s’est arrêtée pendant le contrôle de HCR_EL2 après les ouvertures du média. Le lancement suivant a réussi ce contrôle avec `0x300800c2039`. La cause reste à établir. Le contrôle conserve la comparaison intégrale et rapporte les deux valeurs en cas d’écart.

## Mémoire et interruption pendant la lecture du média

Sous `OB_UC_WINPE=1`, la RAM haute couvre désormais `[0x850000000, 0x8c0000000[` (1 792 Mio au lieu de 6 912). La taille des arguments de démarrage et le mappage de m1n1 partagent cette borne. Mu détermine la taille mémoire depuis les arguments dans [AdtParser.c](https://github.com/paulsmir/apple_silicon_platforms_mu/blob/4ce521db34e2af49f22d3a2dd0e0004a40fad680/Silicon/Apple/AppleSiliconPkg/PrePi/AdtParser.c), contrôlé dans la copie locale. La fenêtre basse de 1 023 Mio utilise un stockage distinct après cette borne. La limite du processus reste à 4 Gio. Le pic résident englobe aussi le moteur et ses traductions.

Le [test d’interruption](../tests/test_winpe_irq.py) s’arrête à la sortie de m1n1 avec une PPI 17 en attente. Il mesure `0x300800c20b9` puis `0x300800c2039` après lecture de l’IAR, fin d’interruption et programmation d’une échéance ultérieure par Mu. Le contrôle final de HCR_EL2 reste intégral. Le banc n’attend que si VI est le seul bit supplémentaire, avec une seule interruption en attente, une priorité admissible et CNTP échu et masqué. Il limite cette attente à deux secondes. L’ancien échec sans valeur relevée ne permet pas de confirmer rétrospectivement cette cause. Comparaison avec la [gestion des registres de liste dans KVM](https://github.com/torvalds/linux/blob/master/arch/arm64/kvm/vgic/vgic-v3.c), sans importer de code KVM.

## Périphériques réellement émulés

Avec la banque réduite et la DSDT d’origine, le pic a atteint 2 946 Mio. Le banc a relevé 58 retours nuls sur 59 appels, puis un accès hors vGIC à `0x502280000`. La [DSDT de Mu](https://github.com/paulsmir/apple_silicon_platforms_mu/blob/4ce521db34e2af49f22d3a2dd0e0004a40fad680/Platform/MacBookAirMid2020Pkg/AcpiTables/DSDT.asl) associe cette adresse à XHC1, avec l’interruption 857. Il n’existe aucun modèle de ce contrôleur USB dans le banc.

Selon [ACPI 6.5, § 6.3.7](https://uefi.org/sites/default/files/resources/ACPI_Spec_6_5_Aug29.pdf#page=454), le statut permet de déclarer un périphérique absent. Le profil monocœur vérifie l’empreinte de la DSDT active et la méthode AML `XHC1._STA`, remplace sa constante par zéro dans la RAM de la VM, puis recalcule et vérifie la somme de contrôle. Les accès inconnus restent bloquants. Cette configuration ne fournit donc aucun clavier USB à Windows. Le FD et le WIM restent intacts.

## Pilotes système et attente du processeur

Avec XHC1 absent, le chargement intégré a produit 70 codes nuls et le même refus pour `sacdrv`. L’initialisation de `USBXHCI` a elle aussi renvoyé zéro. Cette valeur ne prouve aucune communication USB. La sonde au RVA `0xb0184c` a lu zéro au retour de `IopInitializeBootDrivers`. Windows est entré dans `IopInitializeSystemDrivers`, avec 13 passages dans `IopLoadDriver` avant l’arrêt de cet essai. Ces sondes sont propres au WIM épinglé.

Au premier arrêt dans `HalProcessorIdle+0x18`, le PC pointait sur WFI. Le compteur de FIQ avait atteint exactement le quota de 56 320, avec autant d’acquittements et une nouvelle échéance dépassée. Unicorn signalait une exception non traitée. Aucune valeur d’arrêt NT n’était inscrite dans `KiBugCheckData`. Le pic résident était de 2 955 Mio.

Le [gestionnaire de m1n1](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_exc.c) attend à EL2 quand aucune interruption virtuelle ne peut être livrée. Dans [Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/target/arm/op_helper.c), le WFI piégé et la mise en veille physique suivent deux chemins distincts. Les deux fichiers ont été examinés dans les copies locales, les pages distantes étant indisponibles lors du contrôle.

Le moteur WinPE transmet à EL2 le syndrome WFI AArch64 `0x07e00000` sous HCR.TWI. Dans le profil initial, le WFI exécuté dans le gestionnaire consulte les échéances au plus 2 000 fois, avec des pauses de 100 µs. Sans réveil il conserve le chemin d’arrêt du moteur. Le banc vérifie que m1n1 avance ELR de quatre octets. Il ne modifie ni le PC invité ni le code de Windows. Le quota du noyau passe à 2 048 interruptions par seconde de délai hôte, attribuées en une fois. Le moteur consulte aussi les échéances entre blocs EL0.

Pour distinguer processus et activité utilisateur, le banc relève au plus 32 noms courts à l’entrée de `PspInsertProcess` (champ repéré par `PsGetProcessImageFileName`). Une tentative d’insertion ne valide pas l’exécution. La sonde SVC vérifie le vecteur synchrone AArch64 inférieur, le mode sauvegardé et la classe du syndrome. Même un appel système depuis EL0 ne prouve pas qu’une invite accepte des commandes.

Le diagnostic de 280 secondes a observé 25 passages par `IopLoadDriver` et les retours nuls de `IopInitializeBootDrivers`, `IopInitializeSystemDrivers` et `IoInitSystem` aux RVA `0xb0184c`, `0xb00a74` et `0x647474`. Après `NtCreateUserProcess` puis `PspInsertProcess` pour `smss.exe`, le vecteur a traité 9 392 appels SVC depuis EL0. D’autres insertions ont été observées pour `csrss.exe`, `wininit.exe`, `winlogon.exe` et `services.exe`. Le délai a expiré sans invite vérifiée. Le processus a culminé à 2 954 Mio. Il n’y a eu aucun piège WFI pendant cet essai. Le test isolé vérifie séparément le piège EL1, le WFI d’EL2 et son réveil à l’échéance de CNTV.

## Console Windows PE

Après 620 secondes d’exécution du noyau, le banc avait enregistré 158 495 SVC depuis EL0 et 342 731 acquittements de la PPI 18. Le pic résident a atteint 2 951 Mio. Les sondes ont vu `winpeshl.exe`, `Conhost.exe`, `cmd.exe`, un autre `Conhost.exe` puis `wpeinit.exe`. L’affichage GOP de la VM montrait une fenêtre de commande avec `X:\Windows\System32>wpeinit`. Le diagnostic a expiré pendant l’initialisation. Cette image sert de témoin négatif.

Le contrôle visuel de `--continue` exige les quatre noms de programme, la validation du stockage et le passage en EL0. Il vérifie les empreintes des pixels de la première invite et de la commande de démarrage dans la fenêtre de référence. Il recherche ensuite le même préfixe sur une ligne ultérieure, sans texte à droite. Il exige deux observations à la même position à au moins trois secondes d’intervalle et relit la surface après arrêt. Les mesures portent seulement sur la mémoire vidéo invitée. Le test ne lit ni l’écran ni le clavier de macOS. Un changement de police ou de géométrie peut provoquer un faux négatif.

## 29 décembre · Comparer deux relevés de la dernière ligne

Le [démarrage WinPE décrit par Microsoft](https://learn.microsoft.com/fr-fr/windows-hardware/manufacture/desktop/wpeinit-and-startnetcmd-using-winpe-startup-scripts?view=windows-11) distingue le lancement de `Startnet.cmd` et le travail d’initialisation de `wpeinit`. Le profil cherche l’invite sur la dernière ligne occupée dans la zone de référence. Une nouvelle insertion de programme de console annule le premier relevé. La vérification finale relit les pixels à l’arrêt. Cette observation ne garantit ni le succès de toutes les opérations de `wpeinit` ni la réponse à une frappe.

Lors du départ précédent, Ctrl+C a levé `KeyboardInterrupt` dans un rappel ctypes et le moteur a poursuivi l’exécution. Selon la [documentation Python sur les signaux](https://docs.python.org/3/library/signal.html), les exceptions d’un gestionnaire peuvent surgir pendant le travail du fil principal. Le nouveau gestionnaire se limite à mémoriser la demande. Le surveillant suit le principe de [run_bounded](../tests/test_psci_timer.py) sur le moteur Unicorn 2.1.4 du projet. Les [échanges amont sur le démarrage et l’arrêt depuis des fils distincts](https://github.com/unicorn-engine/unicorn/issues/292) constituent un précédent historique. Le [test de boucle AArch64](../tests/test_winpe_vectors.py) vérifie désormais la voie STOP sur notre moteur modifié.

Les sources ont été relues sur GitHub au commit `4ff87e9`. La session n’avait pas d’accès au SSD. L’API GitHub et [la comparaison exécutée avec `scripts/upstream-status.py`](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/actions/runs/52534856547) relèvent dix références stables sur douze. [Asahi m1n1](https://github.com/AsahiLinux/m1n1/commit/4f82848e06c9443e0df4602526fc245fef453de0) a modifié son analyseur ADT. [WatariBoot](https://github.com/ZonatedCord/WatariBoot/blob/91c3ceead18c64936e7bcb3e6849fe92c5548793/docs/STATUS.md) décrit un essai de chargement d’un pilote de clavier SPI dans WinPE sous émulation. Au 28 décembre, la validation de ce pilote sur M1 restait ouverte. Ce travail concerne le clavier intégré du J293. Notre profil J614s monocœur doit d’abord recevoir une entrée purement virtuelle. Aucun pilote importé et aucune mise à jour des versions épinglées.

Le contrôle manuel `[upstream-status]` dans le message d’un commit touchant les fichiers du test déclenche aussi la comparaison des références avec `git ls-remote`. Un écart est signalé indépendamment du résultat des tests du banc. La [tâche GitHub](../.github/workflows/winpe-console.yml) est limitée à la branche de travail. Elle utilise Git et Python sur un exécuteur Linux sans droits d’écriture dans le dépôt. Les essais du média sur le SSD restent indispensables avant intégration.

## 29 décembre · Saisie de `ver` dans la console invitée

Le [clavier de console](../port/winpe_keys.c) ne requiert ni port USB émulé ni pilote Apple. Il exerce l’entrée de `cmd.exe` en utilisant [WriteConsoleInputW](https://learn.microsoft.com/en-us/windows/console/writeconsoleinput) et les [événements KEY_EVENT_RECORD](https://learn.microsoft.com/en-us/windows/console/key-event-record-str). Cela laisse ouverts les essais du contrôleur, des pilotes HID, des dispositions de clavier et d’un clavier interactif.

- Le chemin `--continue` garde le WIM d’origine. Pour `--keys`, le [préparateur](../scripts/winpe_keys.py) contrôle son SHA-256 et la ligne de démarrage exacte. Il compile la sonde en PE ARM64 sans bibliothèque d’exécution C. Il utilise [wimlib-imagex update](https://manpages.debian.org/bullseye/wimtools/wimupdate.1.en.html) 1.14.5 pour ajouter la sonde et remplacer uniquement `startnet.cmd` sur une copie temporaire. Il relit les deux fichiers avant de construire le disque en mémoire. Aucun exécutable Microsoft n’est modifié.
- Le script conserve `wpeinit` au premier plan, mémorise immédiatement [son ERRORLEVEL](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/if) puis lance la sonde par [start /b](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/start) dans la même console. Le script ne contient pas la commande à tester. Un retour nul ne certifie pas la disponibilité de tous les périphériques.
- La sonde lit la ligne du curseur par [ReadConsoleOutputCharacterW](https://learn.microsoft.com/en-us/windows/console/readconsoleoutputcharacter). Elle exige deux lectures de la même invite vide espacées de 3,5 secondes invitées. Elle écrit les huit événements en un seul appel sans nouvel essai. Elle contrôle l’écho sur la même ligne, le résultat de [ver](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/ver) avec la version attendue du profil et une invite vide plus bas. Elle n’écrit aucun texte à l’écran.
- Sur ce noyau uniquement, le banc relève W1 à l’entrée de `NtTerminateProcess` (RVA `0x8d0090`, symboles publics du noyau ci-dessous). Il exige les quatre programmes de console, une seule insertion de `OBKEYS.EXE`, le passage en EL0 et le code `0x4f424b00`. Cette convention de test ne constitue pas une authentification du processus. Le GOP est conservé localement pour contrôle indépendant.

| Octet bas de la sortie | Lecture |
|---|---|
| `0x00` | Retour nul de `wpeinit` et commande vérifiée |
| `0x10` ou `0x20` | Retour de `wpeinit` différent de zéro ou indisponible |
| Unités 1 à 3 | Console incompatible, invite instable ou écriture incomplète |
| Unités 4 à 6 | Écho incorrect, version inattendue ou absence de nouvelle invite |

Sur le banc monocœur du 29 décembre, la sonde a rendu `0x4f424b00`. L’affichage confirme la version 10.0.26100.1 et la nouvelle invite. Le curseur visible dans le BMP final occupe les huit pixels de largeur aux rangées 9 à 12 après le sommet des glyphes, en gris `0xcccccc`. La tolérance précédente aux rangées 11 à 15 refusait cette image. La relecture accepte le fond uni ou ce seul rectangle complet. Les [mesures des deux démarrages](../TESTS.md#winpe-nt) restent limitées au profil monocœur.

## 29 décembre · Clavier interactif ligne par ligne

Le [terminal du banc](../tests/winpe_terminal.py) attend une demande de la [sonde ARM64](../port/winpe_interactive.h) avant de lire l’entrée standard. Chaque ligne complète est contrôlée des deux côtés. Le test accepte `ver`, [cd](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/cd) sans paramètre, [dir /b cmd.exe](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/dir) et [echo](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/echo) suivi d’un message en minuscules ASCII, chiffres et espaces. Les changements de dossier, redirections et séparateurs de commandes sont exclus. Le test n’envoie rien à un interpréteur de commandes de l’hôte.

Le [test ARM64 d’Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/blob/2.1.4/tests/unit/test_arm64.c) montre comment répondre à une lecture MRS de `TPIDRRO_EL0`. La lecture du code et du test `test_arm64_mrs_hook` a été faite dans le cache local, la consultation directe de GitHub par le moteur de recherche ayant échoué. Sur ce profil, le rappel n’est installé qu’à la première insertion de la sonde, en mode interactif. Il traite les requêtes EL0 portant le marqueur de test dans X0. Les autres lectures continuent normalement. Le registre système n’est pas écrit. Ce mécanisme propre au moteur sert au transport de test et n’authentifie pas l’invité.

L’[exemple Microsoft de lecture des événements](https://learn.microsoft.com/en-us/windows/console/reading-input-buffer-events) consomme les événements destinés au lecteur de la console. Pour en laisser la lecture à `cmd.exe`, la sonde utilise [WriteConsoleInputW](https://learn.microsoft.com/en-us/windows/console/writeconsoleinput) puis vérifie la sortie par [ReadConsoleOutputCharacterW](https://learn.microsoft.com/en-us/windows/console/readconsoleoutputcharacter). Avant l’envoi, elle vérifie une dernière fois que le curseur n’a pas bougé. Elle attend ensuite l’écho exact de la commande, une seule ligne non vide de résultat et une nouvelle invite. La réponse est transmise au terminal caractère par caractère. L’hôte la vérifie avant la commande suivante. Aucune frappe partielle n’est rejouée.

Le contrôle amont retrouve dix références stables et les deux écarts AsahiLinux/m1n1 et WatariBoot déjà examinés. Les versions de fabrication restent inchangées.

### Réveil du cœur pendant la saisie

Le premier essai atteint la demande de saisie à la suite de `OBKEYS.EXE` (+997,2 s) et retrouve l’invite vide (+1 002 s). Il s’arrête au premier WFI sans reprise, avant toute commande. Le PC calculé à partir du journal correspond à `HOST+0x211f4`. Le binaire épinglé contient à cet emplacement `MRS X8, SYS_IMP_APL_VM_TMR_FIQ_ENA_EL2`. La comparaison avec [hv_update_fiq](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_exc.c) et [cpu_regs.h](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/cpu_regs.h) identifie les bits de routage des minuteurs physique et virtuel. Cette analyse repose sur les sources locales et les mots d’instruction du binaire.

Le modèle de Mu ne traitait que deux paires de lecture et écriture. Le profil NT étend le même registre simulé aux quatre paires supplémentaires de désactivation et de réarmement. Il garde les contrôles d’opcode et de niveau EL2. Le test `test_fiq_routes` reproduit une exception avant la correction, puis exécute les six séquences du binaire en vérifiant que le bit de l’autre minuteur et un bit témoin survivent. Le code de m1n1 reste inchangé.

Le deuxième essai lit trois réponses dans une même session, mais compte 128 entrées WFI et seulement 127 reprises. Le PC final `HOST+0x200a4` suit le WFI du gestionnaire. Le minuteur virtuel est activé et son seuil n’est pas encore atteint. Un essai synthétique à 500 ms reproduit la sortie anticipée en 0,329 s, avant l’instruction de reprise. Le modèle d’attente est donc trop court pour certains délais de la console. L’échéance exacte du 128e WFI n’a pas été mesurée.

Le [profil Unicorn WinPE](../scripts/uc_el2.py) autorise désormais 40 000 consultations espacées de 100 µs, soit environ 4 s de pauses demandées au maximum, hors temps système. Chaque tour contrôle la demande d’arrêt et la FIQ. La borne couvre la pause initiale de 3,5 s de la sonde. L’ancienne copie mise en cache est reconnue et mise à jour seulement après contrôle de l’empreinte des sources sans la modification locale. Les autres profils ne changent pas. Les tests à 5 et 500 ms passent après recompilation.

Après ces deux corrections, les cinq commandes ont été vérifiées dans le même `cmd.exe` avec 357 reprises sur 357 WFI. Le [relevé complet](../TESTS.md#winpe-nt) distingue les deux échecs antérieurs de la session terminée avec le code 0. La borne reste finie et le comportement lors d’attentes plus longues reste à vérifier.

## 29 décembre · Réponses sur plusieurs lignes et défilement

L’[API de console Windows](https://learn.microsoft.com/en-us/windows/console/window-and-screen-buffer-size) distingue la fenêtre affichée du tampon qui garde les lignes. Le [lecteur de la sonde](../port/winpe_interactive.h) utilise les coordonnées absolues du curseur et la position haute de la fenêtre renvoyées par [GetConsoleScreenBufferInfo](https://learn.microsoft.com/en-us/windows/console/getconsolescreenbufferinfo). Il relit l’écho et les lignes de résultat par [ReadConsoleOutputCharacterW](https://learn.microsoft.com/en-us/windows/console/readconsoleoutputcharacter), même si une ligne est sortie du champ visible. Le déplacement mesuré est la somme des variations de la première ligne visible avant et après chaque commande.

S’il reste moins de 20 lignes sous le curseur, la sonde demande un tampon de 512 lignes à largeur inchangée par [SetConsoleScreenBufferSize](https://learn.microsoft.com/en-us/windows/console/setconsolescreenbuffersize). Elle relit l’invite avant toute frappe. Une géométrie incompatible fait échouer le contrôle avec le code 8. L’agrandissement et son refus sont testés sur la console simulée en C. Le journal de la VM ne mesure pas le nombre de redimensionnements.

Les trois filtres de [dir /b](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/dir) restent limités à `win*.exe`, `wp*.exe` et `w*.exe` dans le répertoire courant. Le banc a relevé les 13 noms attendus directement dans `Windows/System32` avec `wimlib-imagex dir` sur l’image épinglée. Le terminal vérifie l’inventaire sans imposer l’ordre ni la casse, et refuse tout ajout, doublon ou oubli. Les lignes vides sont ignorées. La sonde transmet le séparateur `0x201` entre les lignes non vides et termine par `0x200` sans défilement ou par `0x300` plus le déplacement positif. Les commandes à réponse unique gardent leur contrôle strict.

La relecture GOP avec `--scrolled` ne requiert plus les pixels de la commande de démarrage. Elle vérifie une commande antérieure, une sortie visible et le retour du dernier chevron sur la ligne du bas. Une image seule ne prouve ni le déplacement de la fenêtre ni le résultat de chaque commande. Le chemin standard de `--continue` garde son contrôle de `wpeinit`.

Le contrôle amont retrouve les deux écarts AsahiLinux/m1n1 et WatariBoot déjà examinés. L’appel Git pour AsahiLinux/linux a expiré après 45 s. L’API GitHub a confirmé la révision `8488d50bbc52` sur cette dernière référence, soit dix références stables sur douze. Aucune révision de fabrication modifiée.

Sur la capture du [test complet](../TESTS.md#winpe-nt), la fenêtre de texte commence à 83 px et s’arrête avant la bordure à 563 px. Les glyphes de la dernière invite commencent à 550 px. La grille de lecture a été recalée sur ces mesures et testée avec le curseur visible et invisible.

## Sources comparées

- [m1n1_windows, révision 57541fa](https://github.com/paulsmir/m1n1_windows/tree/57541fa9930776f68beefdf5470b7ac2a25faf73). Le code de diagnostic d’un autre noyau n’apporte pas les adresses de ce WIM. Les [symboles publics de Microsoft](https://msdl.microsoft.com/download/symbols/ntkrnlmp.pdb/9B3C83B580575E719D5592619E29C0531/ntkrnlmp.pdb) et les retours observés servent à identifier les étapes. Voir aussi la [fiche Microsoft sur 0x5C](https://learn.microsoft.com/fr-fr/windows-hardware/drivers/debugger/bug-check-0x5c--hal-initialization-failed).
- [Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/target/arm/helper.c) et [modèle d’exceptions ARM](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/Learn%20the%20Architecture/Exception%20model.pdf). Réutiliser la sélection du niveau cible par le moteur, sans simuler les retours des gestionnaires Windows.
- [Registres Linux](https://github.com/torvalds/linux/blob/master/include/linux/irqchip/arm-gic-v3.h), [tests KVM](https://github.com/torvalds/linux/blob/master/tools/testing/selftests/kvm/lib/arm64/gic_v3.c) et [redistributeur QEMU](https://github.com/qemu/qemu/blob/master/hw/intc/arm_gicv3_redist.c). Ces références servent à comparer les largeurs et le découpage des trames. Le profil de laboratoire limite les opérations aux lignes modélisées.
