# Synchronisation par IPI et interface CPU du GICv3

Le 24 décembre 2026, deux constructions indépendantes du profil optionnel ont produit les [mêmes images m1n1](t6040-ipi.sha256). Les [essais](../TESTS.md#ipi-icc) utilisent ces images dans deux expériences distinctes. La [procédure](../BUILD.md#ipi-build) conserve le profil coopératif et son émulateur pour les régressions.

## Sortie des onze secondaires

Le [banc mémoire](../tests/test_window_ipi.py) relie les douze moteurs avant leur départ. La topologie synthétique inclut les emplacements hôtes 10 à 13. Le [modèle de transport](../scripts/uc_ipi.py) interprète le registre d’envoi global Apple, publie un bit en attente sur la cible et lève une FIQ à une frontière de bloc. L’acquittement emprunte le registre d’état. Les compteurs distinguent les envois, les routes inconnues, les réceptions et les acquittements.

Le [profil m1n1](../port/lab_ipi.patch) refuse l’armement sans `fast_ipi`. Il conserve les deux pages fixes et la fenêtre de 16 Kio du [banc précédent](sync42.md). Seul le primaire demande le changement par SMC.

1. Le primaire confirme sa sortie, publie la génération, ordonne les écritures et appelle `smp_send_ipi` pour chaque secondaire.
2. Les secondaires ont IRQ et FIQ masquées dans DAIF en EL1. Le routage vers EL2 reste actif. Le gestionnaire FIQ de m1n1 acquitte l’IPI, vérifie la génération et confirme l’arrêt. Chaque cœur retire son propre bit du masque.
3. Le primaire attend les douze arrêts et le masque vide avant `hv_rendezvous`. Il retire la traduction. Les douze cœurs exécutent chacun leur invalidation locale. Le primaire attend toutes les confirmations avant de publier la nouvelle traduction et de permettre les retours en EL1.
4. Si le budget expire avant le retrait, l’ancienne traduction reste en place. Après le retrait, la fenêtre reste vide. Les participants qui rejoignent EL2 y restent. Une cible jamais interrompue peut encore exécuter l’invité sur l’ancienne page. Le banc arrête sa mesure après avoir constaté la décision de m1n1.

Le [programme EL1](../port/ipi_guest.S) possède deux variantes. La première publie une cellule par cœur à chaque génération pour détecter une lecture périmée. Dans la seconde, les onze secondaires se contentent de lire la cellule du primaire jusqu’à la valeur finale. Aucune confirmation invitée ne sépare les 64 changements. Le banc sérialise les deux instructions atomiques LSE qui modifient le masque partagé entre moteurs Unicorn. L’invalidation et la publication restent exécutées par m1n1.

## Interface CPU du groupe 1

Le moteur produit un syndrome de registre système en EL2 pour les accès ICC couverts. Le décodeur de m1n1 traite la valeur et les effets. Le [retour dédié](../port/lab_icc.h) permet de réutiliser le chemin de minuteur du profil de laboratoire sans VHE. Le test vérifie les syndromes MRS/MSR, leur sens et leur ordre.

| Registres EL1 | Comportement vérifié |
|---|---|
| ICC_SRE, ICC_CTLR, ICC_BPR1 | SRE à 1, cinq bits de priorité annoncés, fin et désactivation combinées, point binaire fixe à zéro. |
| ICC_PMR, ICC_IGRPEN1 | Seuil sur cinq bits et activation du groupe par cœur. Une désactivation conserve les interruptions dans les registres de liste. |
| ICC_IAR1, ICC_EOIR1, ICC_RPR | Lecture 1023 sous masque, écriture 1023 sans effet sur le PPI, acquittement de 17 après ouverture, priorité active 0x80 puis repos 0xff après la fin. |

La [sonde EFI](../port/irq_probe.c) lit quatre registres sur le primaire. En livraison retardée, elle désactive le groupe 1 puis le réactive avec le PPI 17 et le SPI 89 en attente. Le pilote de Mu conserve son interface mémoire GICC pour traiter les deux IRQ. Les [onze invités secondaires](../port/icc_guest.S) utilisent les registres système pour les acquittements. Le [test](../tests/test_hv_icc.py) impose des états de groupe différents au même instant, puis une barrière avant le premier acquittement valide des douze cœurs.

## Limites et suite

Les IPI hôtes du rendez-vous sont distinctes des interruptions logicielles SGI demandées par l’invité. Le bus de test relie le primaire aux secondaires. Le matériel Apple, la panne du coordinateur et le partage simultané de la FIQ entre IPI et CNTP restent à vérifier. La récupération après arrêt en EL2 reste à concevoir.

Le FD UART est [adapté en mémoire](sync42.md) avec deux lectures d’identifiants assistées. Les onze secondaires sont déjà admis. La découverte des douze trames GICR et les accès ICC ne couvrent ni un pilote Mu GICv3 complet, ni les écritures GICR, ni les SGI invitées, ni la préemption imbriquée. Il reste à réunir PSCI, le rendez-vous mémoire et les IRQ sous Mu, reconstruire le FD cible et tracer le chargement du média EFI ARM64. Aucun essai Windows PE ni déploiement matériel.

## Sources comparées

Les douze références amont ont été contrôlées sans modification des révisions ni des licences.

- [m1n1_windows 57541fa9](https://github.com/paulsmir/m1n1_windows/tree/57541fa9930776f68beefdf5470b7ac2a25faf73/src) fournit l’envoi dans smp.c, l’acquittement et le décodeur ICC dans hv_exc.c et la sélection des interruptions dans hv_vgic.c. Le profil remplace le masque de groupe global qui effaçait les registres de liste.
- [Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/tree/2.1.4/qemu/target/arm) fournit le moteur ARM. Les ajouts de transport et de pièges restent dans une copie séparée.
- [Présentation Arm GICv3 et GICv4](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/Learn%20the%20Architecture/GICv3_v4_overview.pdf?revision=65f91645-cd52-4795-952b-f01095ff5ef8#page=25) et [interface vGICv3 de KVM](https://docs.kernel.org/virt/kvm/devices/arm-vgic-v3.html) pour distinguer l’interface CPU des trames mémoire. Aucune validation KVM effectuée.
