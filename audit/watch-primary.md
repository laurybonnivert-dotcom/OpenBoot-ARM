# Pannes successives et surveillance du CPU 0 · 23 décembre 2026

**Les onze secondaires ont continué à calculer et à acquitter leurs interruptions pendant les 18,102 s de gel du primaire.** La détection fonctionne dans la sonde EFI en émulation. Dans cette variante, aucun secondaire ne prend la direction du shell UEFI. Le [profil suivant](shell-failover.md) prépare la relève et la coupure du minuteur au retrait. [Reproduire les sept essais](../TESTS.md#watch-primary).

## Gel du primaire

Le [banc](../tests/test_primary_watch.py) suspend le moteur du CPU 0 en EL1 pendant la publication d’un lot après deux intervalles de charge. Il vérifie la stabilité de la page, du compteur de programme et du nombre de PPI du primaire. Chaque [gestionnaire secondaire](../port/mu_load.S) lit lui-même le compteur de lots du primaire après EOIR. Il utilise CNTPCT, relit la valeur après deux secondes sans progrès et inscrit l’alerte dans sa propre page. Il conserve aussi le premier lot différent observé après l’alerte.

| Gel du CPU 0 | Charge totale | Alertes sur 11 | Délai observé | Itérations des lots publiés pendant le gel | PPI 17 pendant le gel | Écart maximal entre FIQ secondaires sur la charge |
|---|---:|---:|---|---:|---:|---:|
| 0,600 s | 12,07 s | 0 | — | 3 592 192 | 130 | 275 ms |
| 5,012 s | 12,07 s | 11 | 2,096 à 2,219 s | 41 897 984 | 1 118 | 299 ms |
| 18,102 s, jusqu’à la fin | 20,11 s | 11 | 2,000 à 2,270 s | 162 316 288 | 3 862 | 276 ms |

Les deux colonnes de travail correspondent aux différences des compteurs des onze secondaires entre le début et la fin du gel. Un lot publié représente 4 096 itérations et peut avoir commencé avant le gel. Les délais partent de la dernière progression observée par chaque secondaire. Sur les 18 intervalles complets du dernier gel, chacun a avancé en calcul et en interruptions à chaque relevé. Les onze sommes finales sont exactes. Les pauses de 250 ms entre tranches hôte limitent la charge du Mac. Ces mesures ne permettent pas d’exclure des pauses plus brèves.

Pour les deux gels temporaires, le banc relance le même moteur au point de suspension. Après le gel de cinq secondes, les onze secondaires ont observé la reprise. Mu a retrouvé le shell dans les deux cas. Pour le gel persistant, les 39 appels SMC déjà terminés restent les seuls observés. Le CPU 0 reste dans l’invité. À la fin de la durée demandée, le banc signale la fin du calcul aux seuls secondaires et termine l’essai sans retour de Mu. Aucune élection, demande d’arrêt du primaire ou migration de ses fonctions UEFI.

## Gels et pannes de réarmement des secondaires

La [sonde](../port/psci_probe.c) suit les lots publiés et les PPI acquittés. Elle attend un premier calcul et au moins deux PPI. Si les PPI cessent pendant deux secondes, elle distingue un calcul encore actif d’un gel des deux compteurs pendant au moins deux secondes. Elle vérifie à nouveau les compteurs concernés avant la demande. Le journal par CPU conserve les durées de silence, d’attente à expiration, de confirmation et de blocage du calcul. Les délais sont propres à chaque demande. Seule la réponse OFF de PSCI confirme le retrait.

| Injection | Charge | Résultat PSCI | CPU sains | Itérations des CPU sains sur toute la charge | Écart maximal entre FIQ des CPU sains |
|---|---:|---|---:|---:|---:|
| Minuteurs 11 puis 2 puis 5 | 18,08 s | OFF dans cet ordre | 9 | 206 479 360 | 290 ms |
| Gel du CPU 5 maintenu | 11,06 s | ON après expiration | 11 | 141 565 952 | 282 ms |
| Gel du CPU 11 puis retour tardif | 13,08 s | OFF après 3,262 s | 11 | 171 208 704 | 275 ms |
| Gel du CPU 11 puis minuteurs 2 et 5 | 16,09 s | OFF des CPU 2 et 5 avant le 11 | 9 | 186 220 544 | 284 ms |

- **Pannes successives.** Le [banc](../tests/test_timer_watch.py) injecte les pannes aux intervalles 2, 5 et 8 en exigeant chaque fois la confirmation précédente. Les trois confirmations arrivent respectivement 402, 501 et 401 ms après la demande. Les neuf CPU restants progressent sur huit mesures après le dernier retrait.
- **Gel maintenu.** Le banc suspend toute exécution de la cible, y compris les entrées EL2. Le CPU 5 est détecté après 2,019 s. La demande expire au bout de 2,007 s. Après 40 consultations, la sonde rapporte `EFI_TIMEOUT` et `OB_MU_TIMER_UNCONFIRMED`. Sa page reste réservée. Le shell répond.
- **Chevauchement.** Après expiration de la demande du CPU 11, deux autres minuteurs tombent en panne au sixième intervalle. Mu obtient les deux confirmations en environ 502 ms. Le banc ne libère le CPU 11 qu’ensuite. Il rejoint l’attente WFE en EL2, sans reprendre le calcul invité. Mu confirme son retrait 5,261 s après la demande initiale. Les neuf autres cœurs progressent sur sept mesures supplémentaires.

## Limites et diagnostic

Le gel est injecté après admission dans une boucle de calcul, hors verrou global. L’absence de lot du primaire signale un défaut de progression de la sonde. Elle ne prouve pas une panne physique du processeur. La surveillance dépend du minuteur de chaque observateur. Un gel pendant un appel SMC ou avec un verrou détenu reste à tester. Le [mécanisme de retrait](timer-multi.md) conserve les mêmes contraintes de simulation des IPI et de sérialisation des trois instructions atomiques par cible. Aucun appel collectif à `hv_rendezvous` ou `hv_quarantine_guest` pendant les scénarios de panne.

Lors du retour tardif d’un secondaire entièrement gelé, les exceptions sont masquées en EL2, mais CNTP reste activé et expiré avec CTL égal à 5. Après une panne de réarmement, CTL vaut 7. Le masquage de cette source reste à vérifier avant toute réutilisation. Aucun redémarrage de cœur ni essai sur M4 Pro physique.

Une première exécution de l’ancien scénario de trois pannes avec retour tardif s’est arrêtée pendant le démarrage PSCI après 25 SMC terminés, avant toute interruption de charge ou injection. La relance isolée et la série complète de régression ciblée ont ensuite réussi. Un second arrêt lors du test de gel du CPU 5 s’est produit après 18 SMC, à la création du deuxième moteur secondaire, avant le premier ON_PENDING. La requête UC_QUERY_TIMEOUT a confirmé une expiration interne d’Unicorn sur ce second arrêt. L’origine exacte de l’expiration reste à isoler. Les deux arrêts précèdent les pannes injectées.

Le [banc](../tests/test_psci_timer.py) applique maintenant la même limite par un fil hôte indépendant et mesure le temps écoulé sur une horloge monotone. Il annule et joint le fil avant de réutiliser le moteur. Une expiration provoque un échec explicite sans reprise automatique. Le [test de cette limite](../tests/test_watch_deadline.py) bloque un moteur dans une boucle infinie, vérifie l’expiration et réutilise le moteur. Aucun délai de Mu, PSCI ou CNTP n’a été augmenté.

Avec ce chronomètre, les 46 contrôles locaux et EL2, le contrôle du délai, les sept nouveaux scénarios Mu et l’ancien retour tardif à trois cibles sont passés en une série. Le gel de 0,601 s n’a produit aucune alerte. Les onze secondaires ont détecté les gels de 5,005 et 10,047 s. Seul le premier des deux a été suivi d’une reprise du primaire. Cette série ne suffit pas à exclure une récidive.

Une première version du test de reprise du primaire utilisait aussi le champ réservé au mode d’admission, ce qui déclenchait une vérification d’attente inadaptée. Le scénario de gel possède désormais son propre champ.

## Comparaisons et versions

Les [observateurs entre CPU de Linux](https://github.com/torvalds/linux/blob/204d9a62039b78714199e4e77b03d07618af1f3e/kernel/watchdog_buddy.c) et [ses compteurs de surveillance](https://github.com/torvalds/linux/blob/204d9a62039b78714199e4e77b03d07618af1f3e/kernel/watchdog.c) fournissent un point de comparaison pour détecter la perte de progression depuis un autre cœur. Ici les onze observateurs suivent le même compteur de calcul du CPU 0. Le primaire surveille séparément les onze secondaires. La lecture de [PSCI dans KVM ARM64](https://github.com/torvalds/linux/blob/204d9a62039b78714199e4e77b03d07618af1f3e/arch/arm64/kvm/psci.c) sert à distinguer la consultation de l’affinité d’une simple alerte. Aucun code tiers importé.

Les douze références contrôlées restent stables. La [comparaison m1n1](https://github.com/paulsmir/m1n1_windows/compare/57541fa9930776f68beefdf5470b7ac2a25faf73...896c1cba5723694f5f20952a03e8a2bed79a55ca) distingue les changements dans hv.c, hv_exc.c et hv_vgic.c. Licence, gitlinks et dépendances inchangés. Le [profil épinglé](t6040-timer.sha256), Mu 4ce521db et Unicorn 2.1.4 restent identiques. La sonde de laboratoire est recompilée séparément.
