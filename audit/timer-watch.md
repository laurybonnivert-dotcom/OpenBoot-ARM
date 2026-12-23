# Perte de signal et retrait ciblé en charge · 23 décembre 2026

**Le CPU 0 reste dans Mu et surveille les onze secondaires.** Le [banc](../tests/test_timer_watch.py) reprend le [démarrage PSCI en charge](psci-timer.md) avec le profil t6040-timer. Chaque essai démarre une nouvelle instance de Mu depuis `hv_init` et revient au shell. Les onze appels `CPU_ON` précèdent la panne. La sonde de surveillance est une application EFI de laboratoire, chargée après le démarrage du firmware.

## Résultats en émulation

| Incident et CPU invité | Charge | PPI 17 acquittés | Détection | Première consultation OFF après demande | Mesures après OFF |
|---|---:|---:|---:|---:|---:|
| Signal perdu, CPU 8 | 12,08 s | 3 517 | Aucun retrait | — | — |
| Réarmement interrompu, CPU 11 | 30,17 s | 8 154 | 2,2185 s | 0,4012 s | 26 |
| Réarmement interrompu, CPU 2 | 12,08 s | 3 328 | 2,1391 s | 0,4007 s | 8 |
| IPI retenue, CPU 5 | 10,05 s | 2 773 | Demande émise | Toujours ON | — |

Les échéances et les délais de consultation proviennent du compteur CNTPCT lu par le CPU 0. Le délai de détection commence au dernier progrès du compteur d’interruptions observé par la sonde. La consultation OFF donne le moment où Mu a interrogé PSCI. Le retrait a pu se produire plus tôt. Les durées de charge et les écarts entre FIQ sont mesurés côté hôte. Les totaux de PPI incluent la cible et la phase d’admission.

Sur les deux retraits, les onze autres cœurs ont calculé et reçu des interruptions à chaque intervalle. Les onze résultats finaux sont exacts, soit 528 457 728 itérations pour l’essai du CPU 11 et 206 864 384 pour celui du CPU 2. Le calcul partiel de la cible est exclu. L’écart maximal entre deux FIQ d’un secondaire sain a été de 280 ms. L’intervalle maximal entre deux mesures du primaire a été de 1,01 s. [Commandes de reproduction](../TESTS.md#timer-watch).

## Comment distinguer les trois cas

1. **Perte ponctuelle.** Le [modèle CNTP](../scripts/uc_irq.py) atteint CVAL et positionne ISTATUS, puis omet une fois de lever la FIQ. Au contrôle suivant, si la source reste active, échue et démasquée et que la ligne est basse, le moteur réaffirme le signal. Le test exige la même valeur de CVAL à la première FIQ reçue, puis des échéances strictement croissantes. Il suit le vecteur invité, IAR et EOIR. Les douze sommes doivent être exactes. Cette panne précède l’entrée en EL2. Une perte dans le vGIC après acquittement reste à tester.
2. **Arrêt du réarmement.** Après deux intervalles, le [gestionnaire secondaire](../port/mu_load.S) visé termine un EOIR et reprend le calcul sans écrire TVAL ni CTL. Le minuteur reste masqué. La [sonde EFI](../port/psci_probe.c) ignore le choix de la cible. Après au moins deux interruptions locales, elle repère deux secondes sans nouvelle interruption, un nouveau lot de calcul et un compteur toujours inchangé à la relecture. Le CPU 0 envoie une seule demande privée `0xc200ff01` à m1n1. Il poursuit son calcul entre les interrogations `AFFINITY_INFO`, espacées d’au moins 100 ms.
3. **Signal d’arrêt retenu.** Le banc intercepte l’envoi sans lever la ligne de la cible. Après vingt réponses ON, la sonde laisse les calculs finir, conserve les pages, émet `OB_MU_TIMER_UNCONFIRMED` et retourne `EFI_TIMEOUT`. Le masque conserve les douze cœurs et les douze sommes sont exactes. Le CPU 5 calcule encore sans recevoir de nouveau PPI. Le délai dépassé est le résultat attendu de cet essai seulement.

## Vérifications et limites

- Le [code compilé de m1n1](../port/smp_halt.h) traite la demande sur la cible à l’entrée en EL2. Une IRQ physique émulée représente l’IPI Apple. Le banc laisse le vecteur s’exécuter et arrête le moteur cible sur l’instruction WFE. Il contrôle l’état HALTED, la sortie du masque invité, le drapeau de démarrage, les registres de liste libérés, le PPI masqué et la page de 4 Kio intacte jusqu’à la fin. Les autres moteurs poursuivent leur exécution.
- Le premier contrôle confondait deux états. [La routine ob_psci_offline](../port/smp_recovery.patch) publie l’affinité OFF et conserve l’état d’alimentation local actif. Le test vérifie les deux valeurs séparément. La page et la pile restent réservées. Aucun redémarrage de la cible ni aucune coupure électrique.
- Les sondes refusent tout passage par `hv_rendezvous` ou `hv_quarantine_guest` pendant la charge. L’absence de blocage global est vérifiée par les compteurs individuels, le masque et les sommes finales. Le banc espace les tranches des secondaires de 250 ms. Il ne garantit aucune latence matérielle ni l’absence de pauses plus courtes que les mesures.
- Cette première campagne traitait une cible par exécution. Le seuil de deux secondes est un choix de laboratoire. Les [essais suivants](timer-multi.md) couvrent les défauts simultanés et le retour tardif. Restent à tester un défaut du primaire, un réarmement concurrent de la demande d’arrêt et la concurrence avec le SPI 89. Aucun démarrage physique du T6040.

## Sources comparées

Les douze références amont sont restées stables. La [comparaison m1n1](https://github.com/paulsmir/m1n1_windows/compare/57541fa9930776f68beefdf5470b7ac2a25faf73...896c1cba5723694f5f20952a03e8a2bed79a55ca) montre des changements dans hv.c, hv_exc.c et hv_vgic.c. La licence, .gitmodules et les deux gitlinks sont identiques. Le banc conserve [m1n1 épinglé](t6040-timer.sha256), Mu 4ce521db, Unicorn 2.1.4 et les [licences du profil existant](interrupts.md#hv-timer). La construction a été contrôlée depuis des sources intactes et depuis le profil précédent pour les variantes IRQ et minuteur.

Le [détecteur Linux](https://github.com/torvalds/linux/blob/204d9a62039b78714199e4e77b03d07618af1f3e/kernel/watchdog.c) suit les interruptions périodiques de chaque CPU. Le [test KVM ARM64](https://github.com/torvalds/linux/blob/204d9a62039b78714199e4e77b03d07618af1f3e/tools/testing/selftests/kvm/arm64/arch_timer.c) compare les seuils et compte les interruptions par vCPU. La sonde ajoute ici un témoin de calcul et la confirmation de retrait par la cible. Lecture comparative uniquement, sans import de code.
