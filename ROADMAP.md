# Jalons de recherche

| Version | Critère visé |
|---|---|
| 0.1 | Environnement initial, archive historique séparée |
| 0.2 | Audit, sources épinglées et compilation de référence |
| 0.3 | Profil T6040 et tests de cohérence CPU, interruptions et mémoire |
| 0.4 | Construction UEFI reproductible |
| 0.5 | Premier démarrage UEFI expérimental en simulation |
| 0.6 | WinPE ARM64 en simulation. [Invite et six commandes USB guidées](TESTS.md#winpe-guide) vérifiées à deux CPU, avec correction et pause prolongée. [Six commandes guidées à quatre CPU](TESTS.md#winpe-quad-guide) après le chargement des pilotes. |
| 0.7 | Windows 11 Pro ARM64 |
| 0.8 | Périphériques et stockage |
| 0.9 | Accélération graphique |
| 1.0 | Assistant graphique d’installation |

Le 24 décembre, les [essais mémoire et vGIC](audit/memory-vgic.md) couvrent une fenêtre de 16 Kio à douze CPU et le distributeur du FD de laboratoire. Le [second profil](audit/sync42.md) automatise le rendez-vous coopératif et réunit les adresses du vGIC et de la MADT en émulation. Le [profil IPI et ICC](audit/ipi-icc.md) teste la sortie forcée en EL2 et huit registres système sur les secondaires. Le [profil SGI](audit/gicv3-sgi.md) couvre le pilote GICv3 de Mu, la diffusion et les écritures GICR locales. Le [profil combiné](audit/psci-gic.md) couvre les écritures GICR distantes et deux émetteurs SGI sous charge après admission PSCI. Le [profil Mu recompilé avec le plan 42 bits](audit/winpe.md) atteint l’entrée du noyau Windows PE depuis le disque GPT sur un CPU émulé. Le jalon 0.6 reste partiel. Vérifier ensuite les premières exceptions, les interruptions et la console WinPE. La reproduction indépendante du FD reste ouverte pour 0.4.

Aucune garantie de faisabilité. Toute expérimentation de démarrage physique reste soumise à autorisation explicite.

Le 22 décembre, le [banc QEMU](audit/qemu.md) a exécuté une application de test sous EDK2 générique. Le jalon 0.5 du portage reste ouvert jusqu’au démarrage du firmware cible.

Le 22 décembre, le shell Mu est atteint sur un CPU émulé avec le FD J313 puis avec sa variante ACPI à douze entrées. Le jalon 0.5 reste partiel tant que le paquet cible T6040 et son passage depuis m1n1 ne sont pas validés.

Le 22 décembre, le [transfert assisté depuis la fin de hv_start](audit/mu-handoff.md) atteint Mu puis le shell. Le jalon 0.5 reste partiel. La [traduction mémoire de second niveau](audit/mu-stage2.md) fonctionne désormais dans un scénario distinct. La [reprise d’une lecture après une faute EL2](audit/mu-retry.md) est validée avec un gestionnaire de laboratoire. Mu poursuit son exécution après un [changement de page à chaud](audit/mu-remap.md) sur un cœur émulé. La [reprise via hv_exc_sync](audit/mu-sync.md) aboutit avec une réparation ajoutée en RAM. Le [profil compilé](audit/mu-stop.md) reprend la lecture prévue et arrête le CPU sans proxy sur les refus testés. La [reprise après un échec de pagination](audit/mu-stop.md#restauration-sous-verrou) atteint le shell en mode 2. Le [transfert depuis l’entrée de hv_start](audit/mu-start.md) passe par la publication de l’ADT hôte et atteint le shell avec les deux arbres distincts. Le [démarrage assisté depuis hv_init](audit/mu-init.md) atteint le shell avec le vGIC T6040 compilé et le contrôle de publication de l’ADT. Le jalon 0.5 exige encore la réduction des simulations de plateforme, la cohérence multicœur et le paquet natif T6040.

La [prise en charge de PSCI pour J614s](audit/mu-psci.md) fait progresser les jalons 0.3 et 0.5. Le passage de chacun des onze secondaires en EL1h est vérifié séquentiellement. Pour valider le multicœur sous Mu, il faut encore contrôler la cohérence mémoire et les IRQ en concurrence.

Le [parcours de hv_init_secondary](audit/mu-secondary.md) vérifie désormais le retour de l’initialisation avant la seconde commande SMP, y compris après un retard. Les jalons 0.3 et 0.5 restent partiels. Le routage des interruptions reste à valider.

Le [trajet de la sonde UEFI à m1n1](audit/mu-smc.md) couvre le lancement du CPU 11 depuis le shell et une confirmation tardive. La [reprise dans m1n1](audit/mu-smp-recovery.md) couvre cinq attentes avant le retour de CPU_ON. QEMU vérifie séparément les fonctions de lancement en parallèle. La [surveillance de ON_PENDING](audit/mu-pending.md) et cinq entrées simultanées sous Mu sont vérifiées en simulation. Les [onze entrées parallèles avec le primaire actif](audit/mu-active.md) et la reprise après trois blocages distincts prolongent ces essais. Le [retrait après autorisation et la charge de trois minutes](audit/mu-halt.md) sont vérifiés séparément en émulation. Les jalons 0.3 et 0.5 restent partiels. Il faut traiter l’échec d’un rendez-vous, vérifier les interruptions et la cohérence mémoire sous charge, puis intégrer le client au firmware cible.

Le [rendez-vous ciblé](audit/hv-rendezvous.md) et le refus de commutation sont vérifiés avec Mu complet en émulation. La quarantaine terminale a été exercée sur un profil distinct après retour au shell. Les jalons 0.3 et 0.5 restent partiels. Le [profil de concurrence](audit/psci-parallel.md) couvre dix SMC émis simultanément après le shell et une FIQ tardive après quarantaine. Il faut encore vérifier les interruptions matérielles, les SMC sous charge, la cohérence mémoire et le firmware propre au T6040.

Le [profil de contrôle des commandes en cours](audit/psci-inflight.md) couvre les retours tardifs pendant la préparation de quatre secondaires et le retour de trois CPU absents après la quarantaine de Mu. La cohérence des traductions mémoire entre les cœurs reste à vérifier.

Le [rendez-vous pendant la charge](audit/rv-mixed.md) couvre trois absents dans deux états différents après 180 secondes de calcul. Le [relais intégré à m1n1](audit/interrupts.md#mu-relay) atteint le gestionnaire EFI de Mu via deux machines émulées. Le témoin sans événement expire comme prévu.

Le [profil à un seul moteur](audit/interrupts.md#hv-irq) valide la livraison du SPI 89 depuis hv_start, y compris après un changement de priorité par Mu. Les jalons 0.3 et 0.5 restent partiels. Le [profil depuis hv_init](audit/interrupts.md#hv-timer) relie le minuteur au vGIC et valide les interruptions simultanées sur douze cœurs émulés. Le [parcours combiné](audit/psci-timer.md) couvre désormais le démarrage PSCI des onze secondaires et les interruptions périodiques pendant trois minutes de calcul. La [surveillance par Mu](audit/timer-watch.md) couvre une perte isolée du signal, une panne de réarmement et une demande d’arrêt sans confirmation. La [surveillance de plusieurs cœurs](audit/timer-multi.md) couvre les pannes simultanées de réarmement et un retour en EL2 après expiration. Les [essais de gel](audit/watch-primary.md) couvrent les défauts successifs et la poursuite des calculs secondaires pendant un blocage du primaire. La [relève du shell](audit/shell-failover.md) et la coupure de CNTP au retrait sont testées en émulation. La [commande de calcul](audit/command-recovery.md) conserve sa progression pendant une double panne. Le [CPU 3](audit/arbiter.md) assure la relève après un triple gel avant réservation de la pile. La [restauration sous verrou](audit/lock-recovery.md) couvre aussi un arrêt après chargement du pointeur de pile et avant validation finale. Les commandes sans point de reprise, le transfert des fonctions de gestion EL2, le distributeur et la cohérence des caches restent ouverts.
