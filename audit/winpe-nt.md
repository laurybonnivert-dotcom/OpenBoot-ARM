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

Après séparation du masque, l’essai instrumenté a atteint 2 071 acquittements de la PPI 18 et au moins dix entrées dans `IopInitializeBuiltinDriver`. Le seuil de surveillance de 4 Gio de mémoire résidente a ensuite arrêté le diagnostic (code 91). L’hypothèse d’un épuisement du quota initial de 3 000 interruptions, partagé avec le chargeur, justifie de mesurer la suite avec un quota distinct. Dès l’entrée dans le noyau, le banc accorde au plus 256 interruptions par seconde de délai hôte, sous forme d’un quota global. Le minuteur du système invité détermine leur cadence.

Le mode `--drivers` mesure les retours dans `PnpInitializeBootStartDriver` au RVA `0xb0a260` immédiatement après l’appel à `IopInitializeBuiltinDriver`. Il vérifie W0, le nombre d’entrées et les réarmements de CNTV. Dix retours nuls ne démontrent ni dix pilotes distincts ni la fin de `IopInitializeBootDrivers`.

Le premier essai `--drivers` a mesuré 17 096 FIQ de CNTV et autant d’acquittements de la PPI 18. Le registre de contrôle valait 1 à la sortie et la nouvelle échéance était à venir. Les onze premiers retours contrôlés comprennent dix zéros et un `0xC000025E`. La [table NTSTATUS de Microsoft](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-erref/596a1078-e883-4972-9bbc-49e60bebca55) identifie ce dernier code comme `STATUS_PLUGPLAY_NO_DEVICE`. Windows a poursuivi le chargement après cet événement. Ce seul code ne permet pas de lui attribuer l’absence de console.

La répétition associe l’argument de nom du service à son retour par le pointeur de pile. La sonde lit un descripteur Unicode borné et ne conserve que le dernier composant. Dans l’ordre, `Wdf01000`, `PRM`, `acpiex`, `CNG`, `WindowsTrustedRT`, `WindowsTrustedRTProxy`, `ACPI`, `RAW` et `pcw` renvoient zéro. `sacdrv` renvoie `0xC000025E`, puis `vdrvroot` zéro. Les 17 383 interruptions virtuelles du minuteur ont toutes été acquittées. L’arrêt demandé intervient au retour de `vdrvroot`. Cette mesure ne vérifie pas la disponibilité de la console.

Une exécution s’est arrêtée pendant le contrôle de HCR_EL2 après les ouvertures du média. Le lancement suivant a réussi ce contrôle avec `0x300800c2039`. La cause reste à établir. Le contrôle conserve la comparaison intégrale et rapporte les deux valeurs en cas d’écart.

## Sources comparées

- [m1n1_windows, révision 57541fa](https://github.com/paulsmir/m1n1_windows/tree/57541fa9930776f68beefdf5470b7ac2a25faf73). Le code de diagnostic d’un autre noyau n’apporte pas les adresses de ce WIM. Les [symboles publics de Microsoft](https://msdl.microsoft.com/download/symbols/ntkrnlmp.pdb/9B3C83B580575E719D5592619E29C0531/ntkrnlmp.pdb) et les retours observés servent à identifier les étapes. Voir aussi la [fiche Microsoft sur 0x5C](https://learn.microsoft.com/fr-fr/windows-hardware/drivers/debugger/bug-check-0x5c--hal-initialization-failed).
- [Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/target/arm/helper.c) et [modèle d’exceptions ARM](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/Learn%20the%20Architecture/Exception%20model.pdf). Réutiliser la sélection du niveau cible par le moteur, sans simuler les retours des gestionnaires Windows.
- [Registres Linux](https://github.com/torvalds/linux/blob/master/include/linux/irqchip/arm-gic-v3.h), [tests KVM](https://github.com/torvalds/linux/blob/master/tools/testing/selftests/kvm/lib/arm64/gic_v3.c) et [redistributeur QEMU](https://github.com/qemu/qemu/blob/master/hw/intc/arm_gicv3_redist.c). Ces références servent à comparer les largeurs et le découpage des trames. Le profil de laboratoire limite les opérations aux lignes modélisées.
