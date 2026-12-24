# Mémoire partagée et distributeur du firmware Mu

Le 24 décembre 2026, deux expériences distinctes utilisent la [même image m1n1](t6040-dist.sha256). Les adresses sont propres au laboratoire. Les [instructions de construction](../BUILD.md#dist-build) gardent les profils antérieurs séparés.

## Changer une page vue par douze CPU

La [sonde EL1](../port/window_guest.S) utilise une adresse intermédiaire commune. Chacun des douze moteurs écrit une valeur et son complément, publie le numéro du tour avec STLR, puis relit les douze cellules après LDAR. Une sortie SMC rend la main au banc. Deux pages physiques de 16 Kio alternent derrière cette adresse. Le banc vérifie aussi le contenu physique et l’absence de modification de la page inactive.

Le [coordinateur EL2](../port/lab_coherence.h) suppose un seul rédacteur de la table et des participants maintenus en EL2. Le [banc](../tests/test_window_smp.py) appelle les fonctions compilées une fois les moteurs sortis de l’invité.

1. Chaque CPU confirme son arrêt pour la génération suivante. Le CPU de démarrage vérifie les douze confirmations et le descripteur attendu avant de retirer la traduction.
2. La page reste absente. Chaque moteur exécute la séquence de m1n1 avec DSB ISH, TLBI VMALLS12E1IS, DSB ISH et ISB. Il publie ensuite sa confirmation.
3. Seul le CPU de démarrage peut installer la page suivante, après les douze confirmations. Le banc contrôle le descripteur avant de relancer les invités.

Un secondaire différent est retardé à chaque tour, d’abord avant la confirmation d’arrêt puis avant l’invalidation. Les deux opérations prématurées échouent sans changer le descripteur. Un ancien numéro de génération, une page désalignée, un mauvais descripteur, un autre coordinateur et une seconde publication sont également refusés.

**Limites.** La synchronisation des sorties est imposée par le banc. Le test ne mesure ni la diffusion matérielle d’un TLBI unique, ni les caches du M4 Pro, ni la cohérence DMA. Il faut relier cette séquence à hv_rendezvous, maintenir l’arrêt si une confirmation manque, puis traiter le retour tardif après un retrait. Aucune page ne doit être recyclée sur simple expiration du délai.

## Relier le distributeur à Mu

Le [profil minuteur précédent](interrupts.md#hv-timer) laissait le distributeur du FD en RAM. Le [nouveau profil](../port/lab_dist.patch) retire aussi sa traduction de second niveau. Les accès 32 bits de Mu à GICD et GICC provoquent des exceptions dans m1n1. Le [distributeur](../port/lab_dist.h) conserve l’activation privée et la priorité du PPI 17 pour chaque emplacement hôte. Le SPI 89 de niveau peut cibler uniquement le CPU 0.

Le pilote de Mu lit ITARGETSR0 puis recopie sa valeur sur les cibles des SPI. La première version bloquait dès l’écriture à +0x820. La variante corrigée accepte cette initialisation et ne conserve que la cible du SPI 89. Le champ de taille de TYPER permet le parcours du pilote jusqu’à 1020 identifiants. Seuls deux identifiants ont une source. Les bits absents dans les registres pris en charge restent à zéro.

La [sonde EFI](../port/irq_probe.c) relit les activations, priorités et cible, ferme CTLR, enregistre sa source, vérifie le masque puis rouvre CTLR. Le [banc](../tests/test_hv_dist.py) observe le démasquage de l’AIC avant de produire un événement synthétique 601. Il vérifie les écritures de Mu, le masquage au traitement, le réarmement après EOIR et le retrait final. La page physique témoin du GICD reste intacte.

Le CPU 0 exécute Mu depuis hv_init et hv_start. Les onze secondaires déjà admis exécutent une [sonde EL1](../port/timer_guest.S). Leur minuteur expire alors que le PPI est désactivé. Le banc vérifie l’absence d’interruption virtuelle et de registre de liste occupé avant activation locale. Une barrière exige que les douze PPI et le SPI soient en attente avant le premier acquittement.

**Avant WinPE.** Ce profil utilise encore la vue GICv2 du FD de laboratoire sur 36 bits. Il ne valide ni un distributeur GICv3 complet ni les routes AIC physiques. Il reste à unifier le plan 42 bits, les redistributeurs et les tables ACPI, à tester les changements de cible sous charge avec démarrage PSCI, puis à vérifier le stockage virtuel et le chemin EFI du média ARM64. Aucun démarrage de Windows ni essai sur matériel.

## Références comparées

Douze références amont revérifiées. Aucun changement de révision de fabrication ni ajout de dépendance.

- [m1n1_windows 57541fa9](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vm.c) et [profil de traduction](mu-remap.md). Réutilisation des primitives du banc et du relais existant. Les barrières sont comparées à la [présentation KVM sur les invalidations](https://cdn.kernel.org/pub/linux/kernel/people/will/slides/kvmforum-2020-edited.pdf#page=23).
- [Mu 4ce521db](https://github.com/paulsmir/apple_silicon_platforms_mu/tree/4ce521db34e2af49f22d3a2dd0e0004a40fad680) et [ArmGicV2Dxe bd785032](https://github.com/microsoft/mu_silicon_arm_tiano/blob/bd7850321a762c1eb2f0a3b11bcac0265c863741/ArmPkg/Drivers/ArmGicDxe/GicV2/ArmGicV2Dxe.c), BSD-2-Clause-Patent. Le code assemblé localement détermine les accès testés. La [documentation KVM du vGIC](https://docs.kernel.org/6.9/virt/kvm/devices/arm-vgic.html) sert de point de comparaison pour les fenêtres GICD et GICC.
