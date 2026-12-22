# Initialisation secondaire du profil J614s

## Résultats du 22 décembre 2026

Les [six essais](../tests/test_mu_secondary.py) passent sur le profil t6040-stop. Les [premiers passages PSCI](mu-psci.md) remplaçaient les appels SMP par des simulations. Le nouveau banc exécute les deux commandes dans la même mémoire partagée, en alternant les contextes sur une seule instance Unicorn. Les onze secondaires atteignent chacun EL1h et effectuent une addition de contrôle sur un argument de 64 bits. Ce parcours est distinct du démarrage du shell de Mu sur le CPU 0.

## De CPU_ON à la première instruction

1. Le banc charge le FD de laboratoire et exécute `hv_init` puis `hv_start` jusqu’à l’appel de `hv_enter_guest` du primaire. Il conserve en mémoire les paramètres de `hv_secondary_info` et place une addition suivie d’un NOP à l’entrée invitée.
2. Le gestionnaire de `CPU_ON` appelle `smp_call4`. Le primaire écrit la fonction et ses quatre arguments dans la case du secondaire. Le banc vérifie leur contenu après la barrière de publication. La boucle de `smp_secondary_entry` lit la demande, incrémente le compteur de réception et appelle `hv_init_secondary`. Le primaire quitte sa première attente et entre dans `smp_wait`.
3. Le banc réinitialise les registres de traduction et de vecteur contrôlés avant l’exécution du rappel. Il vérifie ensuite HCR_EL2, VTCR_EL2, VTTBR_EL2, VBAR_EL1, CNTHCTL_EL2, les deux routes de minuteur, les huit registres de liste et la période de 100 Hz du profil sans ECV. La boucle secondaire efface alors la cible. Le primaire relit cette case, quitte `smp_wait`, met à jour son masque invité et publie la seconde commande.
4. Le secondaire accepte cette commande. Le gestionnaire renvoie le succès de `CPU_ON` alors que le domaine est encore en attente. L’exécution traverse ensuite `hv_enter_secondary`, `hv_enter_guest` et ERET. Le banc vérifie l’argument, le résultat de l’addition et l’état ON renvoyé par `AFFINITY_INFO`.

## Retards et pannes

| Essai | Résultat observé |
|---|---|
| Réception et fin de commande retardées sur le CPU logique 8 | Le primaire exécute 12 000 instructions dans chaque phase d’attente avant la reprise. La seconde commande est publiée une seule fois. |
| Aucune fin de commande sur le CPU logique 11 | Effacer la cible du CPU 10 ne libère pas le primaire. Après 12 000 instructions supplémentaires, le domaine reste en attente, le masque invité est inchangé et aucune seconde commande n’a été publiée. |
| Bit WFI absent de la copie de HCR | Le code de m1n1 rétablit le bit avant l’entrée en EL1h. |
| VTTBR_EL2 nul ou cadence du primaire | Le banc arrête chacun des deux essais avant l’effacement de la cible. La détection repose sur les assertions du test. |

La limite en instructions est imposée par Unicorn. Les boucles observées ne fixent aucun délai maximal. Avant toute récupération, il reste à établir comment isoler un secondaire tardif qui pourrait encore utiliser la pile ou le contexte publié. Le [banc SMC](mu-smc.md) couvre désormais une panne après acceptation de la seconde commande et distingue trois blocages avant le retour de CPU_ON.

## Limites du modèle

Le banc appelle directement le gestionnaire PSCI et reprend la boucle secondaire après son réveil initial. Il simule l’envoi et l’acquittement des interruptions interprocesseurs, la MMU hôte du secondaire, la console, `gxf_init` et certains accès aux registres Apple, au vGIC et au minuteur. Les changements de contexte séquentiels ne vérifient ni la cohérence des caches entre cœurs physiques ni le comportement concurrent de Mu. Le [test depuis Mu](mu-smc.md) exerce le vecteur SMC séparément.

## Sources et limites de vérification

- La [fonction hv_init_secondary](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c#L548-L648) de la révision de fabrication 57541fa9 est identique à celle de la [branche de développement 9cd80ac6](https://github.com/paulsmir/m1n1_windows/blob/9cd80ac652ac404e92ae279deeaec8c629d7d184/src/hv.c). Le fichier hv.c est sous licence MIT. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d sont inchangés.
- Le [test amont du lancement SMP](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/python/test_proxyclient/test_m1n1/test_smp_secondary_launch.py) vérifie les barrières et l’ordre des opérations dans les sources. Les [tests du minuteur](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_tick_policy_test.c) et de la [politique WFI](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_wfx_policy_test.c) fournissent les valeurs de comparaison.
- Les [boucles SMP de la révision de fabrication](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/smp.c) servent de référence pour distinguer réception et fin de commande. Les positions des instructions sont propres à [l’image de laboratoire](t6040-stop.sha256). Les empreintes des deux constructions locales concordent.
- Les [douze références de veille](upstream-refs.txt) sont stables lors de la vérification avec `scripts/upstream-status.py`. Les [commandes de validation](../TESTS.md#secondary-el2) réutilisent les images existantes. Aucune modification du firmware ou validation physique.
