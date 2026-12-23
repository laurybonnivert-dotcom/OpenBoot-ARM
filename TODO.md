# Priorités

1. Vérifier la disponibilité de MU_BASECORE 636ae5d4 avant toute tentative de reproduction du profil ANS-DIRECT.
2. Comparer les MPIDR réels au modèle synthétique avant intégration. Vérifier les IPI et le routage inverse du vGIC pour les emplacements hôtes 10 à 13.
3. Comparer le relevé macOS à l’ADT et vérifier les contraintes DART T8110 avant toute intégration du pilote PCIe.
4. Reproduire les essais sous Clang 22.1.8 et relier le [modèle de relais AICv3](audit/interrupts.md) au vGIC de m1n1. Traiter les changements de route et la concurrence sur les registres de liste. Aucun déploiement matériel.
5. Comparer la même séquence d’IRQ avec un GIC virtuel à EL2 sous QEMU. Vérifier la saturation des registres de liste et étendre les refus PSCI depuis Mu aux demandes CPU_ON invalides. Étudier séparément la disponibilité de TCG2 dans un profil de simulation avec TPM.
6. Comparer les noms des nœuds ADT transmis par m1n1 au relevé macOS. Étudier les tailles et les chevauchements réels des réservations CPU avec les zones réservées par iBoot. Vérifier la reproductibilité du FD recompilé. Remplacer la livraison manuelle des interruptions du test ConIn par un temporisateur émulé et vérifier la reprise après une commande invalide.
7. Après le [parcours depuis hv_init](audit/mu-init.md), aligner les bases du vGIC et de Mu. Traiter les lectures ID sous TID3 dans m1n1. Valider le minuteur hors VHE sans adaptation du banc. Vérifier le sort des traductions partielles avant toute réutilisation des pages de l’ADT hôte.
8. Après les [essais de restauration](audit/mu-stop.md), vérifier la quarantaine simultanée de plusieurs CPU. Remplacer les simulations du PMU et des minuteurs par des modèles vérifiés. Étendre le [remplacement à chaud](audit/mu-remap.md) à la cohérence entre cœurs. Relier les interruptions virtualisées au démarrage de Mu.
9. Après les [essais mixtes](audit/rv-mixed.md), vérifier une transition vers PARKING pendant le rendez-vous et les cas où aucun arrêt n’a été demandé. Vérifier le sort des écritures MMU en cours et garder les piles et pages des absents réservées.
10. Faire traiter par Mu le blocage détecté par le banc pendant le calcul, sans interrompre les autres cœurs. Comparer les compteurs lors de SMC concurrents. Vérifier les permissions des pages d’entrée, les caches, les invalidations du TLB et les IPI. Calibrer les délais côté invité.
