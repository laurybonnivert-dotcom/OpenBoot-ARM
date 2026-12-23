# Relève du shell Mu et arrêt des minuteurs · 23 décembre 2026

**Le CPU 1 a repris le shell depuis un point de retour préparé par la sonde EFI.** Le CPU 0 était immobilisé en EL1. Après son retour tardif, le même shell a répondu à une deuxième commande sur le CPU 1. Les CPU 2 à 11 ont continué à calculer et à acquitter leurs interruptions de minuteur.

## Mesures sur douze moteurs Unicorn

| Essai | Shell | Alerte CPU 1 | Première invite | Lots entre les deux premières invites | PPI sur le même intervalle |
|---|---|---:|---:|---:|---:|
| Fin normale demandée | CPU 0 | Aucune | 0,213 s | 2 307 | 188 |
| CPU 0 figé jusqu’au terme | CPU 1 | 2,018 s | 2,385 s | 4 006 | 390 |
| Retour tardif du CPU 0 | CPU 1 | 2,233 s | 2,360 s | 4 189 | 300 |

Pendant le gel maintenu, les dix travailleurs ont publié 4 815 lots et acquitté 434 interruptions avant la première invite. Dans les trois essais, le plus grand écart mesuré entre deux FIQ d’un même travailleur a été de 276 ms.

Le délai d’alerte commence à la dernière progression observée par le CPU 1. Le délai de retour du shell commence à la suspension du moteur primaire par le banc. Le témoin reçoit une demande de fin normale du calcul. Les mesures de travail entre les deux premières invites cumulent les lots publiés de 4 096 itérations et les acquittements de PPI 17 des seuls CPU 2 à 11.

Le [test](../tests/test_shell_failover.py) vérifie chaque travailleur individuellement, y compris entre la réponse et la fin de charge. Il contrôle aussi les sommes finales, les masques de présence, l’absence de quarantaine et les intervalles entre FIQ. Les pauses hôte de 250 ms entre tranches limitent la charge du Mac. Les relevés excluent une perte durable de progression sur les intervalles contrôlés. Ils ne mesurent pas les pauses plus courtes ni les latences du M4 Pro.

## Comment la sonde reprend le shell

1. Après les onze démarrages PSCI, la [sonde](../port/psci_probe.c) désigne le CPU 1 comme arbitre unique. Le [point de retour AArch64](../port/mu_resume.S) enregistre dans la page réservée du primaire la pile, l’adresse de retour, les registres préservés, les paramètres de traduction et le vecteur de Mu. Le CPU 0 entre dans une boucle et un gestionnaire de minuteur sans pile, copiés dans la page réservée. Le code de cette page reste valide après déchargement de la sonde.
2. Le [vecteur du CPU 1](../port/mu_load.S) surveille les lots du CPU 0. Après deux secondes sans progrès et une seconde lecture concordante, il publie sa décision après EOIR. Lui seul écrit le mot de décision à l’offset 144 de la page primaire. La valeur 1 autorise le CPU 0 à revenir normalement. La valeur 2 réserve la reprise au CPU 1. Les observateurs cessent alors d’exiger des lots de calcul.
3. Le CPU 1 sort du gestionnaire par ERET, vérifie la décision, restaure le contexte sauvegardé et réarme CNTP. Il retourne dans la sonde qui rend la main au shell de Mu. Le banc partage la mémoire et les périphériques émulés. Il ne copie pas le contexte d’un moteur dans un autre et ne fixe pas le PC du remplaçant.
4. Le banc vérifie l’emplacement du CPU et le vecteur du firmware à chaque invite. Il attend au moins 1,05 s avant de transmettre `echo OB_REPRISE_OK` sur l’UART, exige l’écho et la sortie de la commande, puis attend une nouvelle invite. Dans le cas tardif, le CPU 0 repart de son propre PC, constate qu’il n’a plus la main, coupe CNTP et rejoint WFE en EL1 avant tout accès à la pile de Mu. Le CPU 1 traite alors `echo OB_CPU1_SEUL`.

## Retrait des secondaires en EL2

Le [profil de laboratoire](../port/timer_park.patch) désactive CNTP sur la cible après masquage des exceptions et exécute ISB avant de publier le retrait. Le [test de retrait](../tests/test_timer_watch.py) vérifie CTL égal à zéro au stade PARKING avant la suppression du bit invité et à l’entrée en WFE. Il vérifie aussi la fin du cycle d’interruption et l’absence de registre virtuel d’interruption actif.

Le CPU 11 entièrement figé a confirmé son retrait 3,256 s après la demande dans le premier essai. Dans le second essai, les CPU 2 et 5 ont cessé de réarmer leur minuteur pendant ce gel. Mu a confirmé leurs retraits en 401 ms chacun et celui du CPU 11 après 5,260 s. Les neuf cœurs sains ont terminé 248 180 736 itérations sur 16,09 s.

Un cœur qui ne répond plus ne peut pas exécuter cette séquence. Il reste ON et ses ressources sont réservées. Le CPU 0 revenu tardivement reste lui aussi ON au sens PSCI. Son attente locale en EL1 est distincte du retrait logique d’un secondaire en EL2.

## Portée et limites

Ces limites décrivent la sonde `--failover`. Le [test suivant](command-recovery.md) utilise une commande distincte qui conserve sa progression et peut confier le shell au CPU 2 si les deux premiers CPU se figent.

- La relève est à usage unique et couvre la boucle isolée de la variante `--failover`. Elle exige un premier lot observé et un CPU 1 opérationnel. La surveillance des retraits secondaires de la variante `--timer-watch` est testée séparément.
- La pile doit être libre de toute activité du primaire. Un gel dans un service UEFI, pendant une commande PSCI ou sous verrou, la défaillance du remplaçant et la réutilisation d’une page de cœur arrêté restent à traiter. Le rôle de CPU de démarrage de m1n1, la destination du SPI 89 et les droits des commandes privées PSCI restent inchangés.
- Les premiers essais ont révélé une reconfiguration superflue du GICC primaire et une alerte après la fin normale du calcul. Le primaire conserve désormais sa banque GICC et le contrôle de progression cesse après la décision. Le contrôle final distingue aussi un moteur gelé dont l’échéance est inchangée d’un cœur revenu en attente avec CNTP coupé.
- [Construction et empreintes](../BUILD.md#build-failover) et [commandes de test](../TESTS.md#shell-failover). Aucune validation physique, modification de démarrage ou installation de firmware.

## Sources comparées

La [spécification PI 1.8 de l’UEFI](https://uefi.org/specs/PI/1.8/V2_DXE_Boot_Services_Protocols.html) réserve SwitchBSP au processeur principal en exercice. Une panne de celui-ci nécessite ici un point de retour préparé. [SetJump et LongJump dans EDK II](https://github.com/tianocore/edk2/blob/ebccdf3d224e8b5a690cc46876a37d1b3a2e5ec6/MdePkg/Library/BaseLib/AArch64/SetJumpLongJump.S) conservent les registres de retour AArch64. Notre sonde prépare en plus l’environnement EL1 du remplaçant. [Le pilote de minuteur ARM de Linux](https://github.com/torvalds/linux/blob/204d9a62039b78714199e4e77b03d07618af1f3e/drivers/clocksource/arm_arch_timer.c) désactive la source lors de l’arrêt. Ces lectures comparatives n’ont entraîné aucun import de code tiers.

Les douze références amont sont restées stables. La [comparaison m1n1](https://github.com/paulsmir/m1n1_windows/compare/57541fa9930776f68beefdf5470b7ac2a25faf73...896c1cba5723694f5f20952a03e8a2bed79a55ca) distingue la base de fabrication et la branche de développement. Mu 4ce521db, Unicorn 2.1.4, licences et dépendances restent inchangés. Le [nouveau manifeste](t6040-park.sha256) tient compte du déplacement des relocalisations et de deux instructions du profil. Le [témoin historique](watch-primary.md) reste reproductible séparément.
