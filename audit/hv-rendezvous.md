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

Les [tests du binaire](../tests/test_rendezvous_el2.py) démarrent avec un état invité préparé. Le banc alterne les contextes, remplace le transport matériel des IPI et simule la sortie du secondaire dans le cas nominal du débogueur. Le retour après relance passe par le code de retrait compilé. Les tests FIQ exercent le dernier branchement. Le démarrage Mu complet sur cette image, la livraison physique des IPI et les courses avec la quarantaine restent à vérifier.
