# Mu, SGI et écritures des redistributeurs GICv3

Le 24 décembre 2026, cinq démarrages en émulation ont atteint le shell après la sonde EFI. Le chemin part de `hv_init` et `hv_start` dans les [images m1n1](t6040-sgi.sha256) reproduites deux fois. [Résultats](../TESTS.md#gicv3-sgi) · [Reproduction](../BUILD.md#sgi-build).

## Comment Mu sélectionne son pilote

Le FD UART épinglé contient les deux branches de `ArmGicDxe`. Le profil précédent assistait la lecture de `ID_AA64PFR0_EL1` et Mu choisissait GICv2. Dans ce profil, l’instruction de DXE atteint le gestionnaire de m1n1 via le vecteur EL2. Ce gestionnaire annonce les registres système GIC. Mu lit `ICC_SRE_EL1`, découvre le redistributeur du primaire et choisit `GicV3DxeInitialize`. Le test contrôle ensuite la programmation de BPR1, PMR, CTLR et IGRPEN1, les écritures privées et chaque paire IAR1/EOIR1. Tout accès à GICC fait échouer le test.

Le [profil 42 bits](sync42.md) reste adapté en mémoire avant exécution. Le pilote de Mu et sa logique de sélection proviennent du FD existant. La lecture de `ID_AA64MMFR0_EL1` de PrePi reste assistée. Lima a signalé un refus de lecture de l’identifiant de session macOS. Le FD complet n’a donc pas été reconstruit.

## Du registre ICC_SGI1R aux cœurs cibles

1. La [sonde EFI](../port/sgi_probe.c) enregistre la SGI 3 auprès de Mu. Elle exécute les instructions MSR. Le [moteur du banc](../scripts/uc_irq.py) fournit le syndrome à EL2 et le [décodeur de m1n1](../port/lab_sgi.h) sélectionne les cibles.
2. Pour une liste, m1n1 convertit chaque indice ACPI en emplacement hôte, filtre l’admission, lit le MPIDR de cet emplacement puis compare les affinités et le masque Aff0. Les deux cibles de la sonde sont les CPU logiques 9 et 11, aux emplacements hôtes 11 et 13. Pour la diffusion, le processeur émetteur est exclu.
3. Chaque SGI distante utilise le masque en attente de m1n1 et une IPI rapide émulée. La cible acquitte l’IPI, puis récupère les demandes. Deux écritures du même bit avant réception produisent une seule demande. Une SGI locale passe directement par la file locale sans émission d’IPI.
4. Le [profil EL2](../port/lab_sgi.patch) utilise l’indice dense du redistributeur pour lire les priorités. Les emplacements hôtes 12 et 13 correspondent aux trames 10 et 11. La lecture directe avec l’identifiant hôte aurait dépassé les douze trames.
5. Le [programme des secondaires](../port/sgi_guest.S) reçoit les IRQ en EL1. Il lit IAR1 et RPR, puis termine le traitement par EOIR1. La SGI 5 a une priorité de 0x40. La SGI 7 a une priorité différente sur chaque secondaire. Sur le primaire, le protocole de Mu appelle le gestionnaire de la sonde pour la SGI 3.

Dans le premier essai, le banc lance les moteurs secondaires après les envois distants pour garantir une réception groupée. Dans le second, les onze moteurs atteignent une barrière en EL1 avant la diffusion. Le banc fournit les états d’admission et les routes du bus émulé. Il observe les destinations, les masques et les interruptions sans écrire les résultats ICC.

## Écritures GICR couvertes

La [gestion locale des trames](../port/lab_gicr.h) décode des accès alignés de 32 bits. Les trames commencent à `0x5100000000` et occupent 128 Kio par CPU. Les lectures de découverte GICR_TYPER restent sur 64 bits.

| Registres | Contrôle du banc |
|---|---|
| WAKER et IGROUPR0 | Trame éveillée, répartition des SGI et du PPI 17 dans le groupe 1. La mise en sommeil reste à développer. |
| ISENABLER0 et ICENABLER0 | Activation et retrait par écriture de bits à 1. Désactiver la SGI 5 conserve la SGI 7. |
| IPRIORITYR | Lecture après écriture, cinq bits significatifs par priorité et ordre des deux SGI. |
| ISPENDR0 et ICPENDR0 | Pour les SGI, lecture des demandes dans le masque logiciel et les registres de liste. Ajout puis annulation avant livraison et pendant un traitement actif. |
| ISACTIVER0 | Lecture des SGI actives. L’annulation d’une nouvelle demande préserve le traitement en cours. L’état actif disparaît à la fin de l’interruption. |

## Limites avant Windows PE

Les cinq essais utilisent le primaire pour Mu et des programmes EL1 dédiés sur les secondaires déjà admis. Le modèle expose un sous-ensemble du groupe 1, un seul SPI fictif routé vers le primaire et le minuteur 17. Les SGI et les interruptions de minuteur ont été testées dans des scénarios distincts. Le [banc combiné](psci-gic.md) vérifie ensuite le démarrage PSCI, deux émetteurs simultanés et les écritures vers une autre trame. La mise en veille, le routage SPI et la saturation des registres de liste restent à valider. Le média utilisé contient la sonde EFI. Aucun chargeur Windows exécuté et aucun démarrage physique.

## Comparaisons et révisions

Les douze références amont ont été revérifiées. Aucune dépendance ni révision n’a été changée.

- [ArmGicDxe de Mu bd785032](https://github.com/microsoft/mu_silicon_arm_tiano/tree/bd7850321a762c1eb2f0a3b11bcac0265c863741/ArmPkg/Drivers/ArmGicDxe) dans la plateforme [4ce521db](https://github.com/paulsmir/apple_silicon_platforms_mu/tree/4ce521db34e2af49f22d3a2dd0e0004a40fad680). La détection et la séquence de programmation ont été comparées aux sources épinglées.
- [m1n1_windows 57541fa9](https://github.com/paulsmir/m1n1_windows/tree/57541fa9930776f68beefdf5470b7ac2a25faf73/src) et [test de demande concurrente](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_sgi_pending_test.c). Réutilisation de la file SGI, de l’acquittement et des registres de liste de cette révision. Le [modèle hors ligne](../port/sgi.c) emploie le décodeur d’une autre révision. Le profil de fabrication consulte les MPIDR de la table SMP.
- [Pilote GICv3 Linux](https://codebrowser.dev/linux/linux/drivers/irqchip/irq-gic-v3.c.html), [spécification Arm GICv3 et GICv4](https://www.scs.stanford.edu/~zyedidia/docs/arm/gic_v3.pdf#page=219) et [banc QEMU du projet](../tests/qemu_sgi.c). Comparaison du regroupement par affinité, des barrières et des contrôles de priorité. Les nouveaux essais utilisent Unicorn 2.1.4.
