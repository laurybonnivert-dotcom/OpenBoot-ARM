# Cinq entrées parallèles depuis le shell Mu · 22 décembre 2026

Le profil `t6040-pending` reprend [t6040-smp](mu-smp-recovery.md). Les cinq attentes avant le retour de CPU_ON conservent leur limite de 8 192 tours par phase. Le [correctif](../port/smp_pending.patch) ajoute un délai entre la réception de la dernière commande et l’admission du secondaire. Deux constructions propres donnent les mêmes [empreintes](t6040-pending.sha256).

Le [profil suivant](mu-active.md) conserve ces essais comme témoins et étend la surveillance après admission. Il lance les onze secondaires avec le primaire actif.

## Délai d’admission

Après réception, [m1n1](../port/smp_pending.h) mémorise CNTPCT_EL0, puis tente de passer de l’offre à l’attente d’entrée. Un secondaire déjà admis garde son état. Le profil de laboratoire accorde une seconde, calculée avec CNTFRQ_EL0. Le contrôle a lieu dans hv_tick, avant le traitement des SMC par PSCI et à l’arrivée du secondaire. Sans aucun de ces événements, le contrôle est différé.

| Cas | Observation |
|---|---|
| Demande en cours | AFFINITY_INFO renvoie ON_PENDING (2). Un doublon renvoie −5 et conserve le contexte initial. |
| Admission avant l’échéance | La cible rejoint le masque, publie ON (0) et entre en EL1h. |
| Expiration avant admission | Le premier contrôle qui gagne la transition atomique publie OFF (1). Une nouvelle demande est refusée (−3). |
| Arrivée après expiration | Le secondaire se gare en WFE à EL2. Sa page reste intacte. La quarantaine globale reste inactive. |

L’expiration et l’admission se disputent le même état par comparaison et échange. Une fois la transition vers l’admission gagnée, le délai cesse de s’appliquer. Une panne entre cette transition, la publication de ON et la première instruction invitée reste à traiter. Le profil ne recycle ni la pile, ni la boîte, ni la page du cœur isolé. Le délai et la politique de refus sont des choix de laboratoire.

## Scénarios intégrés

Le [banc](../tests/test_mu_parallel.py) charge les images complètes de m1n1 et de Mu J614s-lab. Le primaire part de hv_init, passe par hv_start, répare la faute ADT et atteint le shell. La [sonde EFI](../port/psci_probe.c) réserve cinq pages et émet cinq appels CPU_ON successifs sans attendre la première entrée invitée. Les CPU 7 à 11 correspondent aux emplacements 7, 10, 11, 12 et 13. La première série de lectures doit donner cinq fois ON_PENDING.

Chaque secondaire dispose d’un moteur Unicorn et d’une pile distincts. La RAM de m1n1, les tables de second niveau et les deux plages principales de Mu sont partagées. Le banc exécute la réception SMP et hv_init_secondary pour chaque demande. Il suspend le primaire à l’appel suivant et libère les secondaires sur des fils distincts. Une barrière les réunit à hv_enter_secondary et une autre sur leurs pages EL1h avant la première écriture. Le code de la sonde accuse réception sur chaque page. Les appels du primaire et la préparation des secondaires restent séquentiels.

| Essai | Résultat dans Mu | Contrôles supplémentaires |
|---|---|---|
| Cinq entrées | OB_MU_FIVE_OK, 32 SMC, retour au shell | Cinq adresses et confirmations distinctes, cinq états ON, masque invité exact |
| CPU 11 retenu jusqu’à l’échéance | OB_MU_FOUR_OK_ONE_OFF, 32 SMC, EFI_TIMEOUT, retour au shell | Quatre confirmations, CPU 11 seul hors ligne. Après le retour au shell, reprise du CPU 11 jusqu’à WFE sans écriture invitée |

Une répétition a révélé une mise à jour perdue du masque malgré les cinq entrées réussies. Dans Unicorn 2.1.4, [curr_cflags](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/include/exec/exec-all.h#L378) renvoie zéro. Le [traducteur ARM64](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/target/arm/translate-a64.c#L3311) utilise fetch_or pour LDSET. Le [générateur TCG](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/tcg/tcg-op.c#L3356) décompose cette opération lorsque CF_PARALLEL est absent. Le banc vérifie l’opcode LDSETAL et ses deux opérandes, puis sérialise uniquement cette instruction entre les moteurs. Il laisse le binaire écrire le masque. Les cinq cibles utilisent des états individuels distincts. Ce modèle ne suffit pas pour éprouver deux opérations atomiques concurrentes sur le même état PSCI.

Les [six contrôles de délai](../tests/test_mu_pending.py) pilotent le compteur, y compris au bouclage sur 64 bits. L’essai du minuteur exécute le début de hv_tick jusqu’au retour du contrôle d’échéance, avec le watchdog matériel simulé. Le banc simule aussi les signaux interprocesseurs, la préparation MMU hôte, certains registres et les périphériques Apple. Les secondaires exécutent la courte entrée préparée par Mu. Le firmware dérive du J313. La cohérence des caches, le minuteur physique, les IRQ multicœurs et le démarrage natif sur M4 Pro restent ouverts.

## Sources et décisions

- Les [états PSCI d’Arm](https://documentation-service.arm.com/static/5f905c71f86e16515cdc1fd0#page=91) et la [gestion des demandes concurrentes de TF-A](https://chromium.googlesource.com/external/github.com/ARM-software/arm-trusted-firmware/+/852bcd771ee818014437156aad688af7e9fb9f1e) servent de comparaison. Le banc vérifie que le doublon ne remplace jamais le contexte réservé.
- La fabrication reste sur [hv.c 57541fa9](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c#L1468) et [hv_exc.c](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_exc.c#L1837), sous MIT. Les deux fichiers diffèrent du [développement 9cd80ac6](https://github.com/paulsmir/m1n1_windows/tree/9cd80ac652ac404e92ae279deeaec8c629d7d184/src). Les boucles SMP et les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d restent identiques. Les [tests amont de lancement](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/python/test_proxyclient/test_m1n1/test_smp_secondary_launch.py) vérifient l’ordre et les barrières dans les sources.
- Le partage mémoire suit la [discussion sur les moteurs Unicorn](https://github.com/unicorn-engine/unicorn/issues/425). Le banc conserve [Mu 4ce521db, ArmSmcLib et Unicorn 2.1.4](mu-smc.md) et les [licences existantes](../LICENSES.md). Aucune dépendance ajoutée. Les deux passages de la [veille](upstream-refs.txt) confirment ensemble les douze révisions, avec un accès interrompu à Linux au premier passage et à Mu au second.
