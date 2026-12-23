# Pannes de minuteurs simultanées et retour tardif · 23 décembre 2026

**Mu peut obtenir le retrait d’un cœur alors qu’un autre attend encore son signal d’arrêt.** Les [cinq essais](../TESTS.md#timer-multi) ont démarré les onze secondaires via PSCI dans la même instance émulée que le CPU 0. À chaque essai, le shell a repris après la charge. La panne touche le réarmement du minuteur. Le cœur visé continue à calculer tant qu’il reste dans l’invité.

## Résultats

| Panne injectée | Charge | Affinités OFF confirmées | CPU sains | Plus grand écart entre FIQ des CPU sains | PPI 17 acquittés en tout |
|---|---:|---|---:|---:|---:|
| Trois réarmements interrompus | 12,08 s | 2, 5, 11 | 9 | 315 ms | 2 964 |
| Retour tardif du seul CPU 11 | 15,08 s | 11 | 11 | 280 ms | 4 132 |
| Trois pannes, retour tardif du CPU 11 | 20,13 s | 2, 5, 11 | 9 | 280 ms | 4 929 |
| Trois pannes, signal du CPU 11 retenu jusqu’à la fin | 12,06 s | 2, 5 | 9 | 280 ms | 2 994 |
| Arrêt du réarmement sur les onze secondaires | 12,08 s | 1 à 11 | 1 | 13 ms | 1 685 |

Le total des PPI inclut les interruptions des cibles avant la panne. La dernière colonne ne mesure donc pas le débit des seuls cœurs sains. Les intervalles entre deux mesures du primaire n’ont pas dépassé 1,01 s. Chaque cœur sain a progressé dans ses calculs et ses acquittements à chaque intervalle. Les sommes finales sont exactes. Dans le quatrième essai, le CPU 11 est resté ON sans nouveau PPI. Il a lui aussi terminé son calcul. Lors du retrait des onze secondaires, le CPU 0 a exécuté 100 126 720 itérations pendant la charge et poursuivi ses interruptions sur huit mesures après la dernière confirmation.

## Chronologie des trois pannes avec retour tardif

| CPU invité | Emplacement simulé | Silence observé avant la demande | Expiration, avec réponse ON | Première consultation OFF | Consultations de suivi |
|---:|---:|---:|---:|---:|---:|
| 2 | 2 | 2,2255 s | — | 0,4011 s | 4 |
| 5 | 5 | 2,2403 s | — | 0,4005 s | 4 |
| 11 | 13 | 2,2033 s | 2,0056 s | 4,0075 s | 28 |

Les délais d’expiration et de confirmation sont comptés depuis la demande de chaque CPU. Le CPU 11 a été observé OFF **2,0019 s après l’expiration**. La valeur indique le moment de l’interrogation par Mu. Le cœur a pu entrer en attente un peu plus tôt. Les neuf CPU sains ont terminé 312 426 496 itérations au total, en excluant les calculs partiels des cibles. Douze mesures ont suivi la dernière confirmation.

Dans l’essai sur le seul CPU 11, Mu a enregistré l’expiration à 2,0052 s puis OFF à 4,0073 s. Les onze autres cœurs ont terminé 255 287 296 itérations. Dans le témoin sans retour, les 42 consultations du CPU 11 ont toutes répondu ON. La sonde a renvoyé le délai dépassé attendu sans annuler les retraits des CPU 2 et 5.

## Fonctionnement et contrôles

1. Après deux intervalles de progression, le [banc](../tests/test_timer_watch.py) arme ensemble les pannes. Les secondaires cessent de réarmer CNTP après leur prochain EOIR. Ces échéances privées ne tombent pas toutes au même instant.
2. La [sonde EFI](../port/psci_probe.c) surveille les onze compteurs sans lire la liste des cibles. Après au moins deux PPI, elle exige deux secondes de silence, un nouveau lot de calcul et une relecture du compteur d’interruptions. Elle envoie une demande privée par cible. Les SMC du primaire sont successifs. Le banc retient les signaux jusqu’à avoir observé toutes les demandes en attente et au moins une réponse ON par cible.
3. Chaque demande possède son propre délai. La sonde interroge PSCI au plus toutes les 100 ms puis toutes les 250 ms après deux secondes sans confirmation. Le journal de la page primaire conserve les trois durées par CPU. La première expiration reste enregistrée après OFF. La sonde n’émet ni seconde demande d’arrêt ni nouveau CPU_ON.
4. Dans le scénario tardif, le banc attend deux mesures distinctes où la cible est encore active après expiration, avec au moins une seconde entre elles. Il vérifie d’abord les autres confirmations. Une IRQ physique émulée représente ensuite l’IPI. La cible exécute le vecteur de m1n1, [termine son retrait](../port/smp_halt.h) et rejoint WFE en EL2. Le test vérifie l’état HALTED, les masques de présence et d’attente, l’affinité PSCI, l’absence d’interruption résiduelle et la stabilité de la page réservée.
5. Les contrôles refusent un passage par `hv_rendezvous` ou `hv_quarantine_guest` pendant la charge. Le banc vérifie aussi la progression du primaire, les écarts entre FIQ, le retour au shell et la distinction entre `OB_MU_TIMER_RETIRED`, `OB_MU_TIMER_LATE` et `OB_MU_TIMER_UNCONFIRMED`.

## Limites et sources

- Il s’agit du retour d’un cœur en EL2 pour achever son retrait logique. Son domaine reste alimenté. La sonde ne le redémarre pas. Les commandes d’arrêt utilisent une extension privée du laboratoire. Le routage Apple de l’IPI reste simulé.
- Comme à l’admission, le traducteur TCG du profil local décompose certaines instructions atomiques. Le banc vérifie l’instruction, l’adresse et le bit cible avant de sérialiser séparément deux LDCLRAL et un LDSETAL par retrait. Les autres calculs restent actifs. Les pauses hôte de 250 ms entre tranches secondaires limitent la charge du Mac. Ces mesures n’excluent pas des pauses brèves et ne prédisent aucune latence sur le T6040.
- Les douze références amont sont restées stables. La [comparaison m1n1](https://github.com/paulsmir/m1n1_windows/compare/57541fa9930776f68beefdf5470b7ac2a25faf73...896c1cba5723694f5f20952a03e8a2bed79a55ca) montre des changements dans hv.c, hv_exc.c et hv_vgic.c. La licence, .gitmodules et les deux gitlinks n’ont pas changé. Le [profil épinglé](t6040-timer.sha256), Mu 4ce521db, Unicorn 2.1.4 et les [dépendances précédentes](timer-watch.md) sont conservés.
- Comparaison avec [PSCI dans KVM ARM64](https://github.com/torvalds/linux/blob/204d9a62039b78714199e4e77b03d07618af1f3e/arch/arm64/kvm/psci.c) et [les tests PSCI de kvm-unit-tests](https://github.com/kvm-unit-tests/kvm-unit-tests/blob/e1cac567e28134673e623652a6123dc3ebd23dde/arm/psci.c). KVM distingue l’état du vCPU et les appels PSCI. Les tests emploient des masques par CPU et contrôlent les affinités. Ici la confirmation est contrôlée par le primaire en charge, y compris après expiration. Lecture comparative, sans import de code tiers.
- Les [essais suivants](watch-primary.md) couvrent les pannes successives et le gel d’un secondaire ou du primaire. Restent ouverts un retour après la fin de la sonde et la concurrence avec le SPI 89.
