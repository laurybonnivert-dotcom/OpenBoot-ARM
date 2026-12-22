# Priorités

1. Vérifier la disponibilité de MU_BASECORE 636ae5d4 et préparer séparément la référence Mu 4ce521db avec ses dépendances transitives sous Linux ARM.
2. Examiner les tables ACPI compilées et confronter MADT, MPIDR et GICR au modèle invité. Garder les 12 cœurs physiques distincts des vCPU.
3. Étudier les prérequis PCIe et ajouter des tests de sélection de registres sans accès matériel.
4. Reproduire les essais sous Clang 22.1.8 et préparer un banc de simulation. Aucun déploiement matériel.

Priorité après l’essai ACPI : lancer le script Linux dans Terminal, contrôler les journaux Stuart, puis extraire les tables du véritable fichier FD pour comparaison avec les trois tables isolées.
