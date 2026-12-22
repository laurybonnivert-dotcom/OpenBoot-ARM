# Tests du 21 décembre 2026

`sh scripts/test.sh` reconstruit les objets puis lance neuf tests réussis.

- C via ctypes sur macOS, cinq tests : profil réel enregistré, ordre inversé, variantes incompatibles, pointeur nul, adresses invalides ou dupliquées.
- Comparaison de trois dépôts Git synthétiques, un test avec fichiers différents, identiques et absents.
- Gitlinks synthétiques, trois tests couvrant conformité, origine différente et révision différente.

Le test de profil vérifie une correspondance exacte avec la machine de laboratoire. Il ne valide aucun accès matériel. Les objets COFF et ELF ne sont pas exécutés. Aucun test QEMU, Windows, EL2 ou UEFI. Les identifiants Git générés pendant les tests sont artificiels.

Après récupération, neuf tests relancés avec succès. Contrôle réel des deux gitlinks réussi en plus des tests synthétiques. Compilations croisées et limites consignées dans audit/local.md.

## 22 décembre 2026

Huit contrôles SHA-256 réussis et neuf tests hôte réussis. Deux répertoires neufs ont produit deux ELF AArch64 chacun et les mêmes m1n1.bin et m1n1.macho, comparés par cmp. Les empreintes de audit/reference.sha256 sont locales. Aucun test de démarrage.
