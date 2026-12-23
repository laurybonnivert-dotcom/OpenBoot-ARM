# Interruptions sur J614sAP

## Résultat principal

La lecture de la propriété compatible du nœud aic donne aic,3. Dans le fork paulsmir 57541fa9, aic_init sélectionne aic3 pour cette valeur. Le chemin de GICD_IROUTER dans hv_vgic.c appelle smp_get_id puis aic_set_affinity quand une route existe. Dans aic.c, cette dernière fonction quitte immédiatement pour toute version différente de 1. Le routage vers le cœur demandé reste donc à établir sur M4 Pro.

Le banc exécute la fonction du binaire T6040 avec une structure AIC factice. La zone cible se trouve dans la RAM Unicorn. Une sonde surveille toutes ses écritures. Pour l’IRQ fictive 601 et le CPU 13, une écriture du masque 0x2000 apparaît sur le profil v1. Aucune écriture n’apparaît sur v2 ou v3. Ce test ne détermine ni le routage par défaut du contrôleur réel, ni la possibilité de relayer une interruption en logiciel.

## Contrat invité

Le calcul de port/irouter.c accepte les écritures entières alignées de huit octets de 0x6100 à 0x7fd8. Il sépare l’INTID, l’UID de la MADT et le cpu-id hôte. Les accès partiels, les champs réservés et le mode de sélection automatique IRM sont hors du modèle. Toute erreur efface le résultat. Un cœur inconnu ou hors ligne ne doit jamais provoquer de repli implicite sur le CPU 0.

Deux fonctions du binaire enregistrent puis relisent une route fictive 601 vers 89. Elles refusent les doublons et le numéro virtuel réservé 64. La route statique 857 provient du J313 et ne fournit aucune correspondance pour le M4 Pro.

## SGI en attente

Le banc applique le masque de cibles de port/sgi.c à un tableau synthétique de bits en attente par CPU. Il appelle ensuite la fonction hv_sgi_ack_and_take_pending du binaire avec un acquittement simulé. Les envois répétés du même numéro fusionnent. Un bit ajouté pendant le rappel est récupéré par l’échange atomique. Le test vérifie l’ordre des opérations sur un seul fil. L’envoi physique, les registres de liste du GIC, les priorités et les courses réelles restent à vérifier.

## Vérification des projets existants · 22 décembre 2026

Le fichier [upstream-refs.txt](upstream-refs.txt) enregistre les références consultées sur GitHub, désormais douze avec la branche vGIC. Il sert à détecter les évolutions. Les [révisions de fabrication](revisions.txt) restent inchangées. Parmi les huit dépôts déjà relevés, seul WatariBoot a changé de tête. Les branches NT aic_hal_ext et ans_driver concordent avec les références locales.

| Source examinée | Résultat et décision |
|---|---|
| [Windows-on-M1](https://github.com/paulsmir/windows-on-m1/tree/c507c8d00f6617a47814d6ce76a798342e3279f7) | Le gitlink m1n1 57541fa9 descend de la tête principale 9cd80ac6 avec 275 commits supplémentaires. Conserver ce gitlink et Mu 4ffc4744. |
| [m1n1 Windows](https://github.com/paulsmir/m1n1_windows/tree/57541fa9930776f68beefdf5470b7ac2a25faf73/tests) | Réutilisation directe des tests hv_sgi_pending et hv_vgic_redist. Le premier modélise une course autour de l’acquittement. Son émetteur factice évite certains réveils. Dans src/hv_exc.c, hv_vgic3_queue_sgi fusionne les bits mais appelle smp_send_ipi à chaque passage. Le second contrôle huit fenêtres du redistribueur. Notre étude en couvre douze. |
| [NT for ASi](https://github.com/NT-for-ASi/m1n1_windows/blob/6dcca4760cd5b1634f3b52f8f741322d6866d991/src/hv_exc.c) | La file SGI utilise une priorité 0x20. Le gitlink paulsmir tient compte de la priorité du destinataire. Préserver son chemin de livraison pour une future adaptation. |
| [WatariBoot](https://github.com/ZonatedCord/WatariBoot/compare/2a92c8e06886e4089800db638e5eba54fcd3066c...f5f7853258b27d6ec7afbba29e655ac00e84d023) | 472 commits supplémentaires. Les objets Git de el2/tests/test_vgic_sgi.c, el2/tests/test_vgic_smp.c et el2/guest/gic.c sont identiques aux trois objets locaux. Tests existants sur le ciblage, l’exclusion de l’émetteur, l’état privé et la mise en attente. Aucun besoin d’importer la branche pour ces fichiers. |
| [kvm-unit-tests](https://kernel.googlesource.com/pub/scm/virt/kvm/kvm-unit-tests/+/ae58bf18d7bea9fdfb0c08badb5c09ee5b78358d/arm/gic.c) et [QEMU](https://github.com/qemu/qemu/blob/v11.2.0/hw/intc/arm_gicv3_cpuif.c) | Reprendre les scénarios liste et diffusion. Employer le GICv3 de QEMU et spécialiser la vérification pour les identifiants discontinus du J614sAP. Aucune copie de code. |
| [Asahi m1n1](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/smp.c) et [Linux](https://github.com/AsahiLinux/linux/blob/8488d50bbc52ada419f972adb8625a20d0d096a5/drivers/irqchip/irq-apple-aic.c) | Références pour le SMP T6040 et les IPI locales ou interclusters. Distinguer ces IPI du routage matériel d’une IRQ de périphérique. Le support Linux d’AICv3 ne valide aucun pilote Windows. |

Pour reproduire la comparaison des historiques, lancer `git -C upstream/paulsmir/m1n1_windows rev-list --left-right --count 9cd80ac...57541fa`. Le résultat observé est 0 à gauche et 275 à droite. Les deux tests et leurs quatre fichiers sources et en-têtes sont inchangés entre ces révisions.

## Livraison en VM

Le [banc QEMU](qemu.md) ajoute la lecture du GICv3 par les douze vCPU et la détection d’une destination erronée. Les essais par vecteur vérifient ensuite les priorités à EL1. L’intégration du vGIC de m1n1 à EL2 reste ouverte.

## Décodeur de la branche vGIC et comparaison de priorités · 22 décembre 2026

Le [README de Windows-on-M1](https://github.com/paulsmir/windows-on-m1/tree/c507c8d00f6617a47814d6ce76a798342e3279f7) signale la branche hv/vgic-psci-robust. Sa tête 896c1cba descend du gitlink 57541fa9 avec treize commits supplémentaires. La licence, .gitmodules et les deux gitlinks artwork et rust-fatfs sont identiques. Les changements de GPU, d’horloge et de gestion d’énergie restent hors du banc.

- Le [correctif 4644811d](https://github.com/paulsmir/m1n1_windows/commit/4644811d11e474bb04d39b8a9f995669b226c0b0) isole le décodage de ICC_SGI1R_EL1. Le code de référence signalait un accès non traité pour une liste vide. Le modèle OpenBoot commettait une erreur similaire. Le [décodeur à la révision retenue](https://github.com/paulsmir/m1n1_windows/blob/896c1cba5723694f5f20952a03e8a2bed79a55ca/src/hv_sgi_target.c) remplace le décodage local dans le laboratoire. L’adaptateur conserve les conversions cpu-id et UID, la validation de l’émetteur, le filtrage des cœurs en ligne et le masque hôte. Aucun changement dans le firmware m1n1.
- Les tests hv_vgic_diag des deux révisions couvrent la priorité courante, le masque PMR et le maintien de la demande après EOI. La révision 896c1cba vérifie aussi la sélection d’un registre de liste libre dans les limites implémentées. Le [rapport EXP1890](https://github.com/paulsmir/windows-on-m1/blob/c507c8d00f6617a47814d6ce76a798342e3279f7/investigation/VGIC_RUNNING_PRIORITY_EXP1890.md) explique le risque d’une livraison trop précoce. Notre paire de SGI ne reproduit pas le scénario NVMe de Windows.
- [WatariBoot](https://github.com/ZonatedCord/WatariBoot/blob/f5f7853258b27d6ec7afbba29e655ac00e84d023/el2/tests/test_vgic_delivery.c) teste notamment la sélection par priorité, l’exclusion des interruptions actives et les lignes maintenues après EOI. L’objet Git bc20d1f9 correspond au clone déjà disponible. [kvm-unit-tests](https://kernel.googlesource.com/pub/scm/virt/kvm/kvm-unit-tests/+/ae58bf18d7bea9fdfb0c08badb5c09ee5b78358d/arm/gic.c) utilise un gestionnaire EL1h. Le [test OpenBoot](qemu.md) ajoute l’envoi depuis les UID 8 et 11 du modèle à trois clusters, l’état actif et en attente et l’inversion volontaire des priorités.

## Relais logiciel d’une interruption de niveau · 23 décembre 2026

Le premier essai du [modèle C](../port/aic_relay.c) s’exécute dans le [banc ARM64](../tests/test_arm64.py). La paire AIC 601 et SPI 89 est fictive. Le banc donne à aic_ack une structure de version 3 et des décalages de registres synthétiques. Il applique à la table des pointeurs la seule relocation requise par aic_set_mask, vérifiée dans l’image épinglée. Aucune adresse physique du Mac n’est utilisée.

1. Le banc enregistre la route de niveau dans m1n1, lit un événement matériel simulé, vérifie les deux identifiants et masque la source dans la RAM émulée.
2. Le modèle consulte la topologie de la MADT via ob_irouter_plan. Il réserve une boîte par SPI. Une demande en attente ne peut pas être remplacée. Seule la cible encore admissible peut la prendre. Les douze destinations sont testées, y compris les UID 8 à 11 correspondant aux emplacements hôtes 10 à 13.
3. Pour l’UID 11, le banc simule huit registres de liste. Aucun registre libre puis un bit hors plage laissent le SPI en attente. Avec les bits 3 et 6 libres, hv_vgic3_get_free_lr sélectionne 3. Le banc exécute hv_vgic3_inject_irq jusqu’à la tentative d’écriture de LR3 et vérifie l’INTID 89, la priorité 0x40, le groupe 1, l’état en attente et la demande de maintenance.
4. Un acquittement de fin incorrect ne libère pas la boîte. Le banc vérifie la résolution inverse du SPI vers la source 601 et appelle aic_set_mask pour la démasquer après la bonne fin d’interruption.

Le banc orchestre ces fonctions séparément. La lecture des registres libres reste constante entre sélection et écriture. La simulation suppose une gestion sérialisée par le destinataire, une route stable et une source de niveau masquée jusqu’à la fin. Elle ne modélise ni la livraison matérielle de l’IPI, ni la ligne VI, ni l’acquittement réel par Mu. Il reste à gérer les changements de route, une cible retirée définitivement, la concurrence sur les registres de liste et une nouvelle assertion pendant la livraison.

Les [fonctions de routage](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_irq_routes.c) et [aic.c](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/aic.c) sous MIT sont inchangés dans la branche 896c1cba. Le [vGIC de référence](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vgic.c) est sous BSD-2-Clause-Patent ou MIT. La branche de développement modifie le chemin de livraison. Les tests hv_vgic_diag des deux révisions sont rejoués séparément. Le [pilote Linux](https://github.com/torvalds/linux/blob/master/drivers/irqchip/irq-apple-aic.c) sert de comparaison pour les interruptions matérielles et les IPI. Aucun code de pilote ni dépendance supplémentaire n’est intégré.

<a name="mu-relay"></a>

## Du relais m1n1 au gestionnaire EFI · 23 décembre 2026

Le [profil facultatif](../port/relay_vgic.patch) intègre le [relais](../port/relay_vgic.c) dans m1n1. Les numéros 601 et 89 sont fictifs. Le profil ne crée aucune liaison au démarrage. Le banc appelle ob_spi_bind pour une seule route de niveau, après vérification de la puce, de l’AIC, du distributeur, de l’affinité et des conflits de numéros.

1. Mu charge la [sonde](../port/irq_probe.c) depuis le shell. Elle vérifie d’abord les tables ACPI puis enregistre un gestionnaire avec HardwareInterrupt. Le [banc](../tests/test_mu_relay.py) observe l’écriture d’activation dans le distributeur de Mu avant de produire un événement AIC.
2. Le [moteur EL2](../tests/aic_controller.py) exécute hv_exc_irq et aic_ack de l’image relocalisée. Le relais masque 601, consulte IROUTER et réserve la demande. Sur le CPU 0, m1n1 écrit le registre de liste et calcule VI. Un événement de mauvais type, d’un autre die ou de numéro 89 sans route ne peut pas produire ce SPI.
3. Quand VI est levée, le banc simule l’entrée IRQ EL1h. Le pilote GICv2 de Mu lit IAR puis le gestionnaire appelle EndOfInterrupt. Deux accès MMIO invoquent les fonctions IAR1 et EOIR1 du vGIC de m1n1. Le banc ne fournit pas la valeur 89 à la lecture. Il contrôle le résultat de m1n1 et observe l’écriture de Mu.
4. Le relais réarme 601 après l’EOIR du bon CPU si le SPI reste activé et le CPU admissible. La sonde se désinscrit. Le témoin sans événement expire après une boucle bornée. Les deux exécutions reviennent au shell.

### Ce que le banc reproduit

Les deux images complètes s’exécutent dans deux machines distinctes. Mu démarre depuis le FD. Le banc appelle des fonctions du binaire m1n1 avec une structure AIC factice et un distributeur préparé en mémoire. Il simule les registres de liste, le masque de priorité, la ligne VI via une copie de HCR et le signal IPI. L’écriture directe de VI dans le HCR d’Unicorn a bloqué le premier essai. Les tests limitent désormais le temps d’exécution. Le minuteur de saisie du shell reste injecté séparément.

La livraison distante vers le CPU invité 11 est testée séparément en EL2. Le banc observe la demande d’IPI vers l’emplacement 13 puis appelle le drainage sur cet emplacement. Une cible retirée laisse la source masquée. La réaffectation, une nouvelle assertion physique pendant le masquage, les courses entre plusieurs producteurs et la livraison sans pont depuis hv_start restent à vérifier. Aucun essai physique.

### Sources et reproductibilité

Les douze références amont ont été contrôlées. Le profil garde [57541fa9](https://github.com/paulsmir/m1n1_windows/tree/57541fa9930776f68beefdf5470b7ac2a25faf73), artwork 80d14f8b et rust-fatfs 4eccb50d. La [branche de travail amont](https://github.com/paulsmir/m1n1_windows/compare/57541fa9930776f68beefdf5470b7ac2a25faf73...896c1cba5723694f5f20952a03e8a2bed79a55ca) modifie notamment la sélection des registres libres. Ici le relais garde l’indice sélectionné jusqu’à l’écriture locale. Les fonctions AIC et de routage restent celles de la référence MIT. Le vGIC conserve son en-tête BSD-2-Clause-Patent ou MIT.

Le [pilote GICv2 EDK II](https://github.com/tianocore/edk2/blob/master/ArmPkg/Drivers/ArmGicDxe/GicV2/ArmGicV2Dxe.c) et la [documentation Asahi](https://github.com/AsahiLinux/docs/blob/main/docs/hw/soc/aic.md) servent de comparaison. La sonde utilise l’en-tête HardwareInterrupt de EmbeddedPkg fourni avec Mu de laboratoire (BSD-2-Clause-Patent). Aucune nouvelle dépendance à télécharger pour les [essais](../TESTS.md#aic-relay).

<a name="hv-irq"></a>

## Du premier hv_start à l’EOIR dans une seule machine · 23 décembre 2026

Le [profil OB_HV_IRQ](../port/lab_gicc.patch) utilise une seule instance d’Unicorn par démarrage. Aucun second moteur ne fournit la réponse IAR. Après la préparation en mémoire, un seul appel à emu_start couvre hv_start, Mu, le script du shell et le retour à l’invite. L’ancien montage à deux moteurs reste un témoin séparé.

1. hv_start enregistre la route de niveau 601 vers 89 sur le CPU 0 après publication de l’ADT. Le profil de laboratoire choisit la priorité 0x80 du pilote Mu. Les deux identifiants sont fictifs.
2. Le script du shell lance la sonde automatiquement. Lorsque Mu active le SPI, le modèle de périphérique place l’événement dans la mémoire de l’AIC et lève la ligne IRQ physique émulée. La lecture du registre d’événement abaisse la ligne. Le témoin négatif ne lève jamais la ligne.
3. Le CPU prend le vecteur IRQ inférieur en EL2. hv_exc_irq masque la source et le vGIC écrit un registre de liste. m1n1 calcule VI dans le vrai registre HCR_EL2 du CPU émulé. Unicorn arbitre et prend le vecteur IRQ de Mu en EL1h. Le banc observe ce vecteur sans écrire le PC, le SPSR, l’ELR ou le registre IAR de l’invité.
4. Le banc laisse l’adresse GICC de Mu sans traduction de second niveau. hv_exc_sync traite les abandons de données pour les accès 32 bits pris en charge par [l’interface CPU](../port/lab_gicc.c). IAR et EOIR passent par les fonctions du vGIC de m1n1. Mu acquitte 89 et le relais réarme 601 après l’EOIR valide.
5. Le [cas différé](../port/irq_probe.c) ferme le masque avant l’inscription du gestionnaire. Le [test](../tests/test_hv_irq.py) constate un SPI en attente sans VI, puis VI après restauration du seuil par la sonde. L’IRQ arrive une seule fois. Le témoin sans événement revient au shell avec EFI_TIMEOUT.

### Limites

Le banc prépare les tables, les structures AIC et vGIC, le vecteur EL2 et HCR.IMO avant hv_start. Il simule certains registres Apple et le minuteur au démarrage. La source est générée sur l’activation du SPI par Mu. Le distributeur de Mu reste en mémoire simulée et ne configure pas dynamiquement la route de m1n1. Le profil ne traite qu’une interface CPU GICv2 minimale, un SPI de niveau et un cœur. Le registre de point binaire est mémorisé sans modéliser la préemption entre groupes. Les registres ICH ne constituent pas une émulation complète du GICv3.

L’essai ne valide ni hv_init dans cette même exécution, ni le minuteur de saisie, ni la concurrence entre sources, ni l’arrivée d’une interruption Apple physique. Le FD reste dérivé du J313. Le test antérieur à deux moteurs garde sa priorité synthétique de 0x60.

### Références et choix

Les douze références amont sont stables. Comparaison de [m1n1 57541fa9 avec 896c1cba](https://github.com/paulsmir/m1n1_windows/compare/57541fa9930776f68beefdf5470b7ac2a25faf73...896c1cba5723694f5f20952a03e8a2bed79a55ca). Le vecteur assembleur reste inchangé. La construction garde la révision épinglée, les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d et les licences du relais précédent. Le pilote GicV2 de Mu 4ce521db (BSD-2-Clause-Patent) confirme l’ordre des accès et le seuil 0xff.

La [variante locale](../scripts/uc_irq.py) étend les sources de [Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/tree/2.1.4/qemu/target/arm) issues de l’archive vérifiée. Le code QEMU sous GPLv2 reste dans le cache de compilation. La comparaison avec [QEMU ARM](https://github.com/qemu/qemu/blob/master/target/arm/cpu.c) conduit à conserver l’arbitrage existant des lignes physique et virtuelle. L’extension ajoute une entrée IRQ et le stockage par CPU de huit LR, VMCR et ICH_HCR avec lecture de VTR et ELRSR. Elle ne modifie pas la décision de livraison de VI. Aucun binaire tiers publié.

<a name="hv-timer"></a>

## Du minuteur au vGIC depuis hv_init · 23 décembre 2026

Le [profil facultatif](../port/lab_timer.patch) exécute hv_init avant la préparation de la mémoire invitée. Le code de m1n1 règle CNTHCTL_EL2 à 0xc03 sur le chemin sans VHE du banc. Le [test](../tests/test_hv_timer.py) vérifie la valeur, l’ordre des vingt points de contrôle de hv_init, la topologie PSCI, les tables et les délais. Le même moteur exécute ensuite hv_start, Mu, le gestionnaire EFI et le retour au shell.

### Chemin du minuteur

1. Le [moteur ARM64](../scripts/uc_irq.py) conserve les écritures CNTP_CTL et CNTP_CVAL du pilote. Lorsque la fenêtre d’essai est ouverte, il compare le compteur et l’échéance aux frontières de blocs EL1. Une échéance activée et non masquée positionne ISTATUS et la ligne FIQ. Un budget par cœur borne les événements.
2. Dans hv_exc_fiq, [le relais local](../port/lab_timer.h) masque CNTP en conservant ISTATUS. Il vérifie l’admission du cœur et la quarantaine. Il place le PPI 17 de priorité 0x80 dans un registre de liste libre du cœur courant. Une demande en attente reste mémorisée si la liste est pleine ou si le même PPI y figure déjà. Le prochain EOIR traité par le GICC retente la livraison.
3. Le vGIC calcule VI. Le GICC minimal mémorise CTLR, PMR, BPR et la demande de minuteur par emplacement hôte. Mu lit IAR, écrit EOIR, vérifie ISTATUS et réarme le minuteur. Le banc observe les échéances successives. Il ne choisit pas le vecteur de reprise d’une interruption et ne fournit pas la réponse IAR.
4. Le test ConIn dépose la commande et le retour chariot dans l’UART à la première invite. Les interruptions du minuteur permettent à Mu de lire les 26 octets, d’exécuter la sonde ACPI puis de revenir au shell. Le nombre de périodes varie avec l’exécution.

### Simultanéité et limites

Dans les deux scénarios concurrents, le banc ouvre une fenêtre d’une échéance par cœur lors de l’activation du SPI 89. Onze fils exécutent la [sonde EL1h](../port/timer_guest.S) avec des seuils PMR distincts. Ils partagent l’image de m1n1, la mémoire principale et les tables de traduction avec le CPU 0. Chacun a sa page de sonde, sa pile EL2 et ses registres. Les emplacements hôtes sont 0 à 7 et 10 à 13. Le banc prépare les secondaires à l’état déjà admis et les lance par ERET. Il ne rejoue pas CPU_ON dans ces deux essais.

Lors d’une répétition différée, les onze secondaires se sont présentés au premier IAR sans lecture AIC du primaire. Quatre essais isolés ont ensuite réussi sans changement. La première trace ne permet pas de déterminer pourquoi le primaire s’est interrompu. Pour réduire les différences de lancement, le banc prépare les onze moteurs avant hv_start, configure la ligne AIC avant de lancer les fils et synchronise le départ des douze cœurs. Si le primaire revient avant le shell, le test signale son PC et son trajet avant d’attendre les résultats des secondaires.

Chaque fil et le primaire attendent au début du premier IAR après vérification des registres de liste locaux. Les douze PPI et le SPI du primaire sont donc simultanément en attente avant tout acquittement. Cette barrière mesure un recouvrement, sans garantir une arrivée au même cycle. Les retours de fin d’essai vérifient les identifiants, les seuils privés, la désactivation de VI et la libération des registres de liste.

Le modèle reste borné. Il conserve les adaptations des registres Apple, de deux lectures ID, du vecteur EL2 et de la programmation initiale du minuteur de surveillance. Le distributeur du FD J313 reste simulé. Le PPI 17 et la route 601 vers 89 appartiennent à ce banc. Il reste à tester le retrait en cours de livraison, la saturation du minuteur, le routage AICv3 et l’exécution continue avec les onze démarrages PSCI.

### Sources et reproductibilité

Les douze références amont ont été revérifiées. La [comparaison m1n1](https://github.com/paulsmir/m1n1_windows/compare/57541fa9930776f68beefdf5470b7ac2a25faf73...896c1cba5723694f5f20952a03e8a2bed79a55ca) conserve le vecteur assembleur et les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d. Le banc garde m1n1 57541fa9 (MIT, vGIC sous BSD-2-Clause-Patent ou MIT) et [Mu 4ce521db](https://github.com/paulsmir/apple_silicon_platforms_mu/tree/4ce521db34e2af49f22d3a2dd0e0004a40fad680). Le [pilote TimerDxe bd785032](https://github.com/microsoft/mu_silicon_arm_tiano/blob/bd7850321a762c1eb2f0a3b11bcac0265c863741/ArmPkg/Drivers/TimerDxe/TimerDxe.c) sous BSD-2-Clause-Patent explique l’ordre EOIR puis vérification du statut. Le [protocole EFI](https://github.com/tianocore/edk2/blob/master/MdePkg/Include/Protocol/Timer.h) définit l’interface de notification.

Les écritures génériques de [Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/target/arm/helper.c) sont partiellement désactivées. Le [modèle QEMU HVF](https://github.com/qemu/qemu/blob/master/target/arm/hvf/hvf.c) dépend de l’hyperviseur de l’hôte. Le banc conserve l’arbitrage d’Unicorn et ajoute la comparaison de CNTP dans la [boucle TCG](../scripts/uc_el2.py) de la copie locale. Les sources QEMU sous GPLv2 et les binaires restent sur le volume de travail.
