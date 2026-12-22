# Priorités

1. Vérifier la disponibilité de MU_BASECORE 636ae5d4 avant toute tentative de reproduction du profil ANS-DIRECT.
2. Comparer les MPIDR réels au modèle synthétique avant intégration. Examiner PSCI, IPI et le routage inverse du vGIC.
3. Comparer le relevé macOS à l’ADT et vérifier les contraintes DART T8110 avant toute intégration du pilote PCIe.
4. Reproduire les essais sous Clang 22.1.8 et étudier le relais logiciel des IRQ pour AICv3 et les registres de liste du vGIC. Aucun déploiement matériel.
5. Tester une traduction explicite des affinités invitées entre QEMU et le modèle T6040 avant toute utilisation des tables comme descriptions actives. Étudier les diagnostics EDK2 avant WinPE.
