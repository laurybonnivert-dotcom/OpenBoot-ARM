# Commandes SMP en cours et retours désordonnés · 23 décembre 2026

## Défaut reproduit

Sur le [témoin parallèle](psci-parallel.md), le secondaire acquitte la commande et passe le contrôle de livraison. Le banc le suspend sur BLR. L’émetteur termine alors CPU_ON avec −6 et signale l’expiration de la phase 5 ou 7. À la reprise, une instruction suffit pour atteindre le corps de la configuration MMU ou de hv_init_secondary malgré l’annulation.

## Arbitrage par cible

Le [profil optionnel](../port/psci_inflight.patch) ajoute un état RUNNING propre aux deux commandes de préparation. À l’entrée, le secondaire tente la transition atomique PREPARE → RUNNING. Au retour, il tente RUNNING → PREPARE avant de rendre la boîte SMP disponible. En cas de refus ou de quarantaine globale, il rejoint l’attente WFE. L’émetteur unique peut enregistrer un échec terminal dans les deux états. Le secondaire ne peut pas écraser cet échec avec une confirmation tardive.

Une commande qui a gagné l’arbitrage d’entrée peut encore produire des effets locaux. L’annulation ne défait pas les écritures déjà exécutées. Elle bloque le lancement suivant et la réutilisation de la réservation. Après l’offre d’entrée dans l’invité, le protocole distinct de concurrence entre admission et expiration reste inchangé.

## Observations

- [Essais EL2](../tests/psci_overlap.py). Les deux expirations sur BLR atteignent WFE sans entrer dans le corps. Dans deux autres essais, le secondaire a gagné l’arbitrage avant l’expiration. Le banc simule le retour de la configuration MMU hôte. Pour hv_init_secondary, il suspend le prologue à l’appel de gxf_init puis exécute la suite du corps compilé avec les accès de plateforme simulés. Le minuteur est armé, puis le contrôle de sortie bloque le retour à la boucle SMP.
- Les CPU 8 à 11 expirent dans quatre situations différentes. Le banc les reprend de 11 à 8. Les messages, arguments et états d’échec restent réservés. Le CPU 2 accepte ensuite sa propre demande de démarrage. Il s’agit d’un ordonnancement déterministe.
- [Mu complet](../tests/mu_psci_parallel.py). Après les 55 appels de Mu et les dix SMC parallèles injectés depuis EL1, le CPU 11 attend déjà son arrêt. Le banc demande aussi celui des CPU 9 et 10 au gestionnaire EL2. Les trois manquent le rendez-vous obligatoire et reçoivent chacun une relance. Les neuf répondants se mettent en attente. Le banc injecte les FIQ via le vecteur compilé dans l’ordre inverse des relances, 11, 10 puis 9. À chaque étape, une seule cible quitte le masque invité. Les trois pages de 4 Kio et leurs contextes restent identiques. Le diagnostic initial des trois absents est conservé. Aucun arrêt physique n’est déduit de WFE.

Les absents de ce dernier scénario sont tous en STOP_REQUESTED. Un groupe mêlant un cœur actif et un cœur en attente d’arrêt reste à traiter. Les délais réels, la cohérence des caches et le routage AICv3 restent à vérifier. Aucun déploiement matériel.

## Comparaison des sources

Le contrôle réseau des douze références concorde avec le relevé précédent. Entre la [révision de fabrication](https://github.com/paulsmir/m1n1_windows/tree/57541fa9930776f68beefdf5470b7ac2a25faf73/src) et la [branche de développement](https://github.com/paulsmir/m1n1_windows/tree/9cd80ac652ac404e92ae279deeaec8c629d7d184/src), smp.c et memory.c sont identiques. Les changements de hv.c ne modifient pas le corps de hv_init_secondary. Ces trois fichiers sont sous licence MIT. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d du témoin sont conservés.

La [documentation Linux sur les complétions](https://docs.kernel.org/scheduler/completion.html) décrit la durée de vie des ressources après expiration. Le [code PSCI de Trusted Firmware-A](https://github.com/ARM-software/arm-trusted-firmware/tree/master/lib/psci) sépare la demande de mise en route et son achèvement. Ici, les deux phases de préparation de m1n1 utilisent la réservation atomique existante. Aucun code tiers supplémentaire ni nouvelle dépendance.
