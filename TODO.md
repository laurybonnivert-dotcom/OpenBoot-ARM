# Priorités

1. Vérifier la disponibilité de MU_BASECORE 636ae5d4 avant toute tentative de reproduction du profil ANS-DIRECT.
2. Comparer les MPIDR réels au modèle synthétique avant intégration. Examiner PSCI, IPI et le routage inverse du vGIC.
3. Étudier les prérequis PCIe et ajouter des tests de sélection de registres sans accès matériel.
4. Reproduire les essais sous Clang 22.1.8 et préparer un banc de simulation. Aucun déploiement matériel.
