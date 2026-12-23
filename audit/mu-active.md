# Onze secondaires avec le CPU 0 actif · 22 décembre 2026

Le profil `t6040-active` complète [le témoin à cinq secondaires](mu-pending.md). Les deux compilations propres de m1n1 donnent les mêmes [empreintes](t6040-active.sha256). Le banc charge le binaire complet et le FD de laboratoire J614s dérivé du J313. Le shell de Mu exécute la [sonde EFI](../port/psci_probe.c) avec onze pages réservées distinctes.

## Comment mesurer l’activité du primaire

Le CPU 0 envoie onze CPU_ON successifs. Le banc vérifie onze réponses ON_PENDING avant de lancer les onze fils secondaires. Les emplacements hôtes sont 1 à 7 et 10 à 13. Le [test intégré](../tests/test_mu_active.py) utilise douze moteurs Unicorn et les plages de RAM communes du témoin. Il synchronise les onze secondaires à l’entrée de hv_enter_secondary puis après admission. Les cœurs qui entrent dans l’invité se retrouvent aussi en EL1h avant la première écriture.

La sonde du CPU 0 incrémente un compteur à l’offset 24 de la première page et relit les onze confirmations à l’offset 16 de chaque page. Chaque secondaire doit lire deux valeurs strictement croissantes du compteur dans sa propre vue de la RAM. Le banc contrôle chaque écriture du compteur en EL1h sur le CPU 0. Les fils sont lancés à la première écriture. Le primaire attend leur résultat côté banc uniquement à l’interrogation PSCI qui suit la boucle. Le nombre de tours dépend de l’ordonnancement de l’hôte et ne mesure pas un temps de démarrage matériel.

## Jusqu’où annuler un lancement

Le [correctif](../port/smp_active.patch) conserve une échéance avant admission et en ajoute une seconde après admission. Chaque phase dispose d’une seconde simulée. L’horodatage du secondaire est indépendant de la réception de l’accusé par le primaire. La commande préparée reste réservée au même CPU. Le contrôle final dans [m1n1](../port/smp_active.h) intervient après la sauvegarde de la pile EL2 dans hv_enter_guest, avant la publication du masque et de l’état ON. Le détour assembleur conserve X0 à X4 et le registre de retour.

L’expiration et l’autorisation finale se disputent le même état par comparaison et échange. Si l’expiration gagne, m1n1 publie OFF et une reprise tardive rejoint WFE en EL2. Si l’autorisation gagne, la cible peut encore reprendre. Le primaire conserve alors la page et évite de relancer le cœur. Le tick, l’arrivée de la cible et les appels PSCI peuvent constater l’échéance. Sans exécution de ces contrôles, l’expiration est différée.

| Scénario | CPU 11 au contrôle final de Mu | Autres secondaires | Reprise après le shell |
|---|---|---|---|
| normal | ON, écriture confirmée | Dix confirmations | Aucune reprise nécessaire |
| admitted | Arrêt avant l’autorisation finale, puis OFF à échéance | Dix confirmations | WFE en EL2, aucune écriture |
| publishing | Autorisation acquise et masque publié, encore ON_PENDING | Dix confirmations | Publication ON puis écriture sur la page réservée |
| silent | ON en EL1h avant la première écriture | Dix confirmations | Écriture tardive sur la page réservée |

Les quatre essais ci-dessus vérifient chacun 50 SMC et le retour au shell. Le cinquième, `race`, reprend le CPU 11 entre le résultat ON_PENDING de la dernière consultation et la lecture de sa confirmation. Mu constate l’écriture et relit une seule fois l’affinité. Ce 51e appel confirme ON et évite de signaler une panne à tort. Dans les trois cas encore bloqués au dernier relevé, la boucle EFI s’arrête après 8 192 tours et renvoie EFI_TIMEOUT. Cette limite est distincte du délai de m1n1. Le banc avance le compteur physique simulé avant le second relevé des affinités. Le masque final attendu est 0x3cff, ou 0x1cff si seul le CPU 11 est isolé. Le [test direct](../tests/test_mu_admission.py) contrôle aussi les échéances indépendantes, les doublons, le tick sans interrogation, l’arrivée à l’échéance et un arrêt juste avant ERET.

Trois autres essais directs suspendent plusieurs CPU après admission. Un seul passage dans hv_tick traite onze blocages (masque 0x1), six blocages alternés (0x1455) ou les CPU 4 à 7 (0x3c0f). Le banc lit les onze états avant tout autre SMC, puis reprend en ordre inverse chaque contexte expiré. Les cœurs concernés se garent en EL2. Le primaire répond encore à PSCI_VERSION. Ces trois essais alternent les contextes sur un moteur, séparément des démarrages Mu à douze moteurs.

## Limites et suite

Les commandes initiales et la préparation SMP sont séquentielles. Les entrées s’exécutent en parallèle avec la boucle UEFI du primaire. Les secondaires effectuent une écriture de confirmation sur leur page. La charge durable des douze cœurs et les SMC concurrents avec les modifications du masque restent à tester. Le banc synchronise l’instruction LDSETAL comme [dans le profil précédent](mu-pending.md). La MMU hôte des secondaires, la signalisation, les compteurs et une partie des registres Apple sont simulés.

Après l’autorisation finale, un cœur qui ne revient jamais peut rester dans le masque, y compris avec l’état ON_PENDING. La sonde signale le défaut et préserve le contexte. Pour retirer ce cœur, il reste à établir un arrêt confirmé et à tester les rendez-vous de l’hyperviseur, le TLB et les IRQ. Aucun démarrage sur M4 Pro.

## Références comparées

- La fabrication garde [hv.c](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c) et [hv_asm.S](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_asm.S#L156-L187) sous MIT. La [révision de développement 9cd80ac6](https://github.com/paulsmir/m1n1_windows/blob/9cd80ac652ac404e92ae279deeaec8c629d7d184/src/hv_asm.S) ne contient plus les deux contrôles de quarantaine présents dans la fabrication. Ces contrôles sont conservés dans le profil. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d restent inchangés.
- Les [tests SMP amont](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/python/test_proxyclient/test_m1n1/test_smp_secondary_launch.py) vérifient les barrières, la persistance du contexte et le choix du CPU cible dans les sources. Le [test SYSTEM_OFF](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_psci_off_hold_contract_test.py) couvre un arrêt global. Les [états d’affinité de TF-A](https://github.com/ARM-software/arm-trusted-firmware/blob/master/lib/psci/psci_common.c) servent de comparaison. Le contrôle de la première écriture est propre à la sonde.
- Les [douze références de veille](upstream-refs.txt) sont stables à la seconde vérification. La première interrogation de Linux a expiré. Le profil réutilise [Mu et ArmSmcLib](mu-smc.md) et [Unicorn](mu-pending.md) sans nouvelle dépendance. Voir les [licences](../LICENSES.md) et les [commandes de reproduction](../TESTS.md#active-mu).

La [suite avec t6040-halt](mu-halt.md) teste le retrait sur retour en EL2 et la progression des douze cœurs pendant trois minutes. Les limites ci-dessus décrivent le profil témoin t6040-active.
