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
