# Initialisation secondaire du profil J614s

## État au 22 décembre 2026

Le [test proposé](../tests/test_mu_secondary.py) reste à exécuter sur le banc ARM64. Les [onze passages PSCI précédents](mu-psci.md) observaient la demande de hv_init_secondary sans exécuter son corps. Ils restent le point de comparaison. Le nouveau parcours utilise la même [image épinglée](t6040-stop.sha256) et laisse les sources de m1n1 inchangées.

## Déroulement prévu

1. Charger le FD de laboratoire et exécuter hv_init puis hv_start jusqu’au premier appel de hv_enter_guest. Ce point fournit la structure hv_secondary_info préparée par le CPU 0. Le banc remplace ensuite la première instruction invitée par une addition de contrôle.
2. Appeler le gestionnaire compilé de CPU_ON et enregistrer les arguments du premier smp_call4. Suspendre l’émulation à smp_wait. Le domaine PSCI doit rester en attente, sans ajout du secondaire au masque invité.
3. Sauvegarder le contexte du primaire, sélectionner la pile et l’emplacement SMP du secondaire et remettre à zéro les paramètres de traduction et de vecteur contrôlés. Exécuter le rappel demandé, puis vérifier HCR_EL2, VTCR_EL2, VTTBR_EL2, VBAR_EL1, CNTHCTL_EL2, les deux routes de minuteur, les huit registres de liste et la période secondaire à 100 Hz du profil sans ECV.
4. Si les contrôles réussissent, restaurer le primaire et simuler le retour de smp_wait. Vérifier la seconde commande SMP, reprendre le contexte secondaire initialisé et contrôler le passage par hv_enter_secondary, hv_enter_guest et ERET. L’addition en EL1h doit restituer l’argument incrémenté. Le gestionnaire AFFINITY_INFO doit alors indiquer ON.

## Ce que les essais peuvent établir

Un essai retire le bit WFI de la copie de HCR pour tester sa remise en place par m1n1. Deux autres injectent une racine de traduction nulle ou la période de démarrage du primaire. Dans ces deux cas, **le banc** interrompt le scénario avant de simuler la fin de l’attente. Cette vérification ne démontre aucun mécanisme de récupération de m1n1 en cas de panne ou de perte de réponse.

Les changements de contexte sont séquentiels sur une seule instance Unicorn. La communication SMP, la MMU hôte du secondaire, gxf_init et certains accès aux registres Apple, au vGIC et au minuteur restent simulés. Le test appelle directement le gestionnaire PSCI. Le chemin complet d’un SMC émis par Mu, la concurrence des cœurs et les interruptions matérielles restent à établir.

## Sources et limites de vérification

- La [fonction hv_init_secondary](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c#L548-L648) de la révision de fabrication 57541fa9 est identique à celle de la [branche de développement 9cd80ac6](https://github.com/paulsmir/m1n1_windows/blob/9cd80ac652ac404e92ae279deeaec8c629d7d184/src/hv.c). Le fichier hv.c est sous licence MIT. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d sont inchangés.
- Le [test amont du lancement SMP](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/python/test_proxyclient/test_m1n1/test_smp_secondary_launch.py) vérifie les barrières et l’ordre des opérations dans les sources. Les [tests du minuteur](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_tick_policy_test.c) et de la [politique WFI](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_wfx_policy_test.c) fournissent les valeurs de comparaison.
- La session du Mac était indisponible. Les [douze références de veille](upstream-refs.txt) ont été comparées via GitHub. Les [commandes de validation locale](../TESTS.md#secondary-el2), y compris upstream-status.py, restent à relancer. Aucune nouvelle compilation, exécution du banc ou validation physique n’est revendiquée.
