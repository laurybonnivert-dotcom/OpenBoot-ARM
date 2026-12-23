# Rendez-vous EL2 sur T6040 · 23 décembre 2026

Le [correctif expérimental](../port/rendezvous.patch) s’applique après t6040-active. Il sépare le changement facultatif de CPU du débogueur des rendez-vous obligatoires. Les appels du proxy qui synchronisent les temps ou terminent l’invité restent stricts. Si un CPU ne répond jamais, ils conservent le diagnostic de panique. Aucun CPU n’est déclaré hors ligne à distance.

## Problème et solution

Dans la [révision de fabrication](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c), hv_switch_cpu annonce sa cible avant le rendez-vous. Le [client](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/proxyclient/m1n1/hv/__init__.py) sait déjà traiter un refus. Le correctif réutilise cette possibilité. Le client affiche encore le même message pour une cible indisponible et pour un délai dépassé.

- Le proxy détient le verrou global. Il refuse un indice hors plage, y compris MAX_CPUS, un autre transfert en attente, une quarantaine et un secondaire sans autorisation finale.
- L’attente conserve le budget de 1 000 000 lectures. Le masque des absents reste intact en cas de refus. Seul un transfert facultatif peut rendre la main après expiration. Le proxy revérifie la cible avant de publier hv_want_cpu.
- Un cœur peut avoir choisi la voie rapide d’une FIQ avant la publication du rendez-vous, puis consommé l’IPI. Le [gestionnaire](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_exc.c) corrigé relit le signal après le service local, juste avant le retour rapide. Le banc reproduit cet ordre de décision. La fréquence de cette course sur matériel reste inconnue.

## Vérification hors ligne

Le [test](../tests/test_rendezvous.py) contrôle cinq empreintes SHA-256, applique le correctif à une copie et compile les fonctions C extraites avec le [banc hôte](../tests/rendezvous_host.c). Les réponses aux IPI, les registres de la condition FIQ et la réaction terminale sont simulés. Le test vérifie les onze destinataires, les absents, le retrait pendant l’attente, la quarantaine et la nouvelle tentative. Il reprend aussi le [test amont du retour rapide](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_fiq_fast_path_test.c).

La première version du correctif a passé 13 contrôles sous Linux x86-64. Les 19 contrôles portables existants couvrent le profil J614s, les comparaisons Git, les gitlinks, le support EFI simulé et la veille des références. Ces résultats recoupent la suite publiée. Ils ne constituent pas une nouvelle régression complète. L’application des huit correctifs successifs sur les fichiers concernés de la révision épinglée est vérifiée.

La [branche de développement](https://github.com/paulsmir/m1n1_windows/blob/9cd80ac652ac404e92ae279deeaec8c629d7d184/src/hv.c) et la [variante vGIC](https://github.com/paulsmir/m1n1_windows/blob/896c1cba5723694f5f20952a03e8a2bed79a55ca/src/hv.c) ont les mêmes fonctions de rendez-vous et de sélection de CPU que la fabrication. Comparaison avec [Linux arm64](https://github.com/torvalds/linux/blob/master/arch/arm64/kernel/smp.c) pour l’attente bornée et le signalement des absents, sans import de code. Les fichiers m1n1 modifiés sont sous MIT. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d ne changent pas. Le script de veille a rencontré une erreur de certificat TLS sous Linux. Les douze [références suivies](upstream-refs.txt) ont été contrôlées via GitHub et concordent.

## Variante combinée sur le Mac

La veille réseau des douze références réussit aussi depuis macOS. Les deux constructions de t6040-halt avec OB_RENDEZVOUS=1 donnent les mêmes [empreintes](t6040-rendezvous.sha256). Les [15 contrôles hôtes et 7 essais directs EL2](../TESTS.md) passent avec le correctif final.

À la 500 000e lecture du masque, m1n1 relance uniquement les secondaires T6040 encore présents, démarrés et en STOP_REQUESTED. La relance ne change ni l’état PSCI ni la limite de 1 000 000 lectures. Cela borne le nombre de lectures, sans garantir une durée en millisecondes.

| Situation injectée | Observation en émulation ARM64 |
|---|---|
| CPU 11 de retour à la relance | Le CPU hôte 13 exécute son retrait, rejoint WFE et le rendez-vous réussit. |
| Aucune réponse | Le masque reste intact et le banc intercepte la panique obligatoire. |
| Changement de CPU | Le débogueur reçoit un refus si le rendez-vous expire ou si la cible doit s’arrêter. Une réponse normale autorise le transfert. |
| FIQ après sélection du chemin rapide | La relecture du signal impose le chemin sérialisé si la demande est arrivée, sinon le retour rapide reste possible. |

Les [tests du binaire](../tests/test_rendezvous_el2.py) démarrent avec un état invité préparé. Le banc alterne les contextes, remplace le transport matériel des IPI et simule la sortie du secondaire dans le cas nominal du débogueur. Le retour après relance passe par le code de retrait compilé. Les tests FIQ exercent le dernier branchement. Les essais suivants ajoutent le démarrage de Mu. La livraison physique des IPI reste à vérifier.

## Mu complet et refus de commutation

Les douze références suivies concordent après une nouvelle tentative réseau. La recherche Web n’a pas donné de test spécifique de quarantaine pour ce port. La comparaison repose sur les sources locales épinglées sous licence MIT, sans changement de dépendance ni de gitlink. Le [gestionnaire de référence](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_exc.c) traite les SMC reconnus avant la prise de bhl. Le proxy prend ce verrou séparément. La première tentative d’injection au point d’entrée PSCI a donc échoué au contrôle de propriété du verrou.

Le [banc combiné](../tests/test_mu_combined.py) choisit les [adresses contrôlées](../scripts/mu_layout.py) avant de charger les sondes. La comparaison des symboles dans les ELF bruts montre une page de texte supplémentaire de 16 Kio. Les adresses de Mu et la RAM de travail restent fixes. La première exécution a détecté un pointeur de lancement encore décalé de cette page. La correction conserve la comparaison du pointeur et la protection en lecture et exécution de tout le texte. Les binaires passent un contrôle SHA-256 avant la création des moteurs.

Le [test de commutation](../tests/mu_switch.py) suspend la consultation juste avant PSCI. Il modélise une entrée distincte du proxy, exécute la prise de bhl, demande le CPU 1 et laisse le CPU 11 sans réponse. Les dix autres réponses et le transport des IPI sont simulés. Le binaire exécute l’attente, la relance et le refus. Le test vérifie que seul le bit 13 reste présent avant de libérer le verrou et de reprendre la consultation. Les quatre lectures PSCI renvoient ON. La sonde termine ses 55 appels et retrouve le shell.

## Expiration obligatoire et quarantaine expérimentale

Le [proxy](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_exc.c) a deux rendez-vous obligatoires. Le premier précède la synchronisation du temps et le second précède la sortie de l’invité. Continuer dans ces chemins après un échec risquerait de laisser un CPU exécuter l’invité avec un état incompatible. Le [correctif optionnel](../port/rendezvous_quarantine.patch) réutilise la [quarantaine existante](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c) et la [barrière de retour](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_asm.S).

- Seul le primaire T6040, propriétaire unique de bhl, sans CPU épinglé ni transfert en attente, peut déclencher ce chemin. Tous les absents doivent être des secondaires connus encore démarrés en STOP_REQUESTED. Un mélange avec un cœur sans demande d’arrêt conserve la panique de référence.
- Le primaire mémorise le masque des absents, publie la quarantaine avant de libérer bhl et suspend le watchdog. La diffusion générale de quarantaine intervient après la relance ciblée. Les répondants qui acquièrent ensuite le verrou le relâchent et rejoignent WFE. Un cœur en retard efface son propre bit lors de son arrivée. Le diagnostic initial reste en mémoire.
- Les [tests directs](../tests/test_rv_quarantine.py) exécutent les deux appels obligatoires du proxy compilé. Pour simuler la commande de sortie, le banc remplace les traductions de diagnostic et le transport UART. La panique, la sortie de l’invité et WFE sont des points d’arrêt contrôlés. Les essais incluent la reprise tardive, deux absents, un ensemble mixte, une prise récursive de bhl et le chemin facultatif.
- La quarantaine est terminale pour cet invité. Elle ne prouve ni l’arrêt physique du cœur absent ni la possibilité de recycler ses pages. Une course avec un SMC déjà engagé, la livraison matérielle et les délais du watchdog restent à étudier.

Le [scénario complet](../tests/mu_isolate.py) démarre la seconde variante de m1n1 et Mu, provoque la demande non confirmée et vérifie le shell. Le banc injecte ensuite un rendez-vous obligatoire. Les dix réponses initiales sont modélisées par les sorties EL1 et la mise à jour du masque. Après la diffusion générale, chaque moteur répondant exécute la prise de verrou compilée puis atteint son propre WFE. Le primaire et dix secondaires sont observés. Le bit 13 reste réservé au CPU invité 11, en STOP_REQUESTED, sans publication OFF. Aucun redémarrage ni retour au shell après la quarantaine.
