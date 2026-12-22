# OpenBoot ARM · 22 décembre 2026

v0.2 en cours, premiers travaux v0.3. Les trois images m1n1 du profil release J313 sont compilées séparément. Deux compilations du prototype T6040 ont donné les mêmes images. Treize tests hôte réussis et contrôles statiques des images. Aucun démarrage simulé ou physique. Aucun firmware Mu ou Windows déployé.

Le prototype ajoute la reconnaissance CPU, la sélection du décalage SMP et la définition UART. Le code Windows reste adapté au J313. Le prototype ne permet pas de lancer Windows sur le Mac. Aucun réglage de sécurité ou de démarrage modifié.

La révision Mu épinglée dépend d’un commit MU_BASECORE indisponible. Une référence antérieure séparée permet de poursuivre l’étude. Voir [le bilan technique](audit/port.md), [les essais](TESTS.md) et [la suite](TODO.md).
