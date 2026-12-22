# Priorités

1. Vérifier la disponibilité de MU_BASECORE 636ae5d4 avant toute tentative de reproduction du profil ANS-DIRECT.
2. Comparer les MPIDR réels au modèle synthétique avant intégration. Examiner PSCI, IPI et le routage inverse du vGIC.
3. Comparer le relevé macOS à l’ADT et vérifier les contraintes DART T8110 avant toute intégration du pilote PCIe.
4. Reproduire les essais sous Clang 22.1.8 et étudier le relais logiciel des IRQ pour AICv3 et les registres de liste du vGIC. Aucun déploiement matériel.
5. Étendre le test SGI à une entrée par vecteur IRQ et à un émetteur du troisième cluster. Comparer les tests de priorité et de réinjection de WatariBoot et m1n1 avant adaptation à EL2. Étudier séparément la disponibilité de TCG2 dans un profil de simulation avec TPM.
