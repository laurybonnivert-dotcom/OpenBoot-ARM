# Priorités

Mise à jour après clonage : voir audit/local.md pour les vérifications locales qui remplacent les constats Web initiaux.

1. Récupérer l’archive v0.1 séparément, comparer son contenu sans écraser ce dépôt. Relancer scripts/fetch.sh avec accès GitHub. Consigner les SHA et distinguer HEAD des gitlinks.
2. Examiner les six fichiers m1n1, les ancêtres communs et les différences de licence. Vérifier T604XFamilyPkg et les branches aic_hal_ext et ans_driver. Contrôler les sous-modules imbriqués.
3. Reproduire la référence J313 isolée avec la chaîne requise. Archiver versions, commandes, empreintes ELF et résultats de tests. Ne pas importer de code avant revue.
4. Définir un contrat invité séparé. Tester hors ligne la cohérence des tables MADT, GICR, réservations mémoire et framebuffer. Évaluer le banc QEMU de WatariBoot sans confondre machine virtuelle et SoC Apple.
