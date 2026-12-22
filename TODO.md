# Priorités

1. Vérifier la disponibilité de MU_BASECORE 636ae5d4 avant toute tentative de reproduction du profil ANS-DIRECT.
2. Comparer les MPIDR réels au modèle synthétique avant intégration. Examiner PSCI, IPI et le routage inverse du vGIC.
3. Comparer le relevé macOS à l’ADT et vérifier les contraintes DART T8110 avant toute intégration du pilote PCIe.
4. Reproduire les essais sous Clang 22.1.8 et étudier le relais logiciel des IRQ pour AICv3 et les registres de liste du vGIC. Aucun déploiement matériel.
5. Comparer la même séquence d’IRQ avec un GIC virtuel à EL2 sous QEMU. Vérifier la saturation des registres de liste et le traitement PSCI des MPIDR inconnus en réutilisant les essais de hv/vgic-psci-robust. Étudier séparément la disponibilité de TCG2 dans un profil de simulation avec TPM.
6. Comparer les noms des nœuds ADT transmis par m1n1 au relevé macOS. Étudier les tailles et les chevauchements réels des réservations CPU avec les zones réservées par iBoot. Vérifier la reproductibilité du FD recompilé. Remplacer la livraison manuelle des interruptions du test ConIn par un temporisateur émulé et vérifier la reprise après une commande invalide.
7. Après le [transfert depuis hv_start](audit/mu-start.md), traiter l’échec de publication de l’ADT dans m1n1 avant hv_enter_guest. Ajouter le cas T6040 à hv_vgicv3_init, résoudre l’indexation des CPU et vérifier que Mu utilise les mêmes bases que le contrôleur. Étendre ensuite la simulation à hv_init et à la préparation des registres invités.
8. Après les [essais de restauration](audit/mu-stop.md), vérifier la quarantaine simultanée de plusieurs CPU. Remplacer les simulations du PMU et des minuteurs par des modèles vérifiés. Étendre le [remplacement à chaud](audit/mu-remap.md) à la cohérence entre cœurs. Relier les interruptions virtualisées au démarrage de Mu.
