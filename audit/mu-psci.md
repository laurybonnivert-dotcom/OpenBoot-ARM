# Initialisation PSCI du J614s et passage des secondaires en EL1

## Résultat du 22 décembre 2026

Le [profil compilé t6040-stop](../scripts/reference.sh) exécute hv_psci_init dans [hv_init](mu-init.md). Avec le jeu de données J614s, le code construit un système, trois groupes de quatre cœurs et douze domaines CPU. Le banc vérifie l’état des verrous, les parents, le nombre de descendants, les affinités et les états de départ. Le CPU 0 et ses parents sont actifs. Les autres CPU sont éteints du point de vue de l’invité.

Le démarrage complet atteint le shell de Mu sur le CPU 0. Un [essai distinct](../tests/test_mu_psci.py) fait passer successivement les onze secondaires en EL1h. Chacun exécute une addition ARM64 sur son argument X0. Les onze passages partagent un seul processeur Unicorn, avec sauvegarde et restauration du contexte primaire entre deux passages.

## Identifiants et domaines

Le [code T6040](../port/psci_t6040.h) lit les nœuds de l’ADT hôte synthétique avec les fonctions ADT de m1n1. Il contrôle la taille de chaque propriété avant copie et compare cpu-id, logical-cpu-id, reg et les affinités de la table SMP à la [topologie du banc](topology.md). Les domaines PSCI et les redistributeurs du vGIC utilisent le même ordre logique.

| Groupe | Indices PSCI | Emplacements SMP | Affinités invitées hors bit 31 |
|---|---|---|---|
| E | 0 à 3 | 0 à 3 | 0x0 à 0x3 |
| P1 | 4 à 7 | 4 à 7 | 0x10100 à 0x10103 |
| P2 | 8 à 11 | 10 à 13 | 0x10200 à 0x10203 |

Les emplacements 8 et 9 restent inutilisés. Un identifiant inconnu, une propriété incohérente ou un échec d’allocation fait renvoyer faux à hv_init avant la configuration du vGIC. Le [correctif](../port/psci.patch) réutilise la construction amont des domaines. Il initialise les indices de comparaison des parents et renseigne chaque élément du tableau des CPU lors de la création des nœuds.

## Appels et transfert

- Le test écrit un contexte d’exception puis appelle directement hv_handle_psci_smc. Les fonctions reconnues sont VERSION, FEATURES, AFFINITY_INFO au niveau 0 et CPU_ON. Les variantes 32 bits tronquent les arguments et les variantes 64 bits conservent les bits hauts. Le profil de laboratoire renvoie NOT_SUPPORTED pour les autres fonctions, y compris les demandes d’arrêt, de veille et de redémarrage.
- La recherche accepte la présence ou l’absence du bit 31. Toutes les composantes d’affinité doivent correspondre. Les éléments vides ne participent jamais à la recherche. Une cible absente renvoie INVALID_PARAMETERS et un hôte indisponible renvoie OPERATION_DENIED. Le contrôle de l’entrée secondaire se limite à une adresse non nulle et alignée sur quatre octets.
- CPU_ON réserve le domaine par une transition atomique OFF → ON_PENDING. Le code de [hv_start_secondary](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c#L622-L648) publie l’adresse et les arguments dans la case hôte. Le test vérifie les deux demandes SMP, le masque et les arguments. Une seconde demande pendant cette phase renvoie ON_PENDING.
- Le banc sélectionne le contexte secondaire via TPIDR_EL2 et une pile dédiée. Le code de hv_enter_secondary relit le contexte et confirme le domaine juste avant hv_enter_guest. Sans demande en attente, le test constate l’appel à la quarantaine avant tout ERET. Sur le trajet normal, les essais contrôlent le passage en EL1h, la pile EL2 sauvegardée, le résultat de l’addition et les réponses ON puis ALREADY_ON.

## Limites et prochaine vérification

Le banc simule la disponibilité SMP, l’allocation des verrous, les appels interprocesseurs, la MMU secondaire et la console. Ce premier test observe uniquement l’appel de hv_init_secondary. Le [banc complémentaire](mu-secondary.md) exécute son corps ainsi que les deux commandes SMP en mémoire partagée. Le test n’envoie pas encore un SMC depuis Mu. Il reste à raccorder le vecteur d’exception, vérifier les interruptions, traiter un secondaire qui ne confirme jamais son démarrage et observer des cœurs concurrents. Aucun accès au gestionnaire physique d’alimentation du Mac. Les autres variantes de la puce T6040 restent hors de ce profil.

Le compilateur signale toujours une comparaison signée et un chemin sans retour dans la routine amont hv_psci_find_max_off_level. Le profil de laboratoire ne propose pas les commandes de mise hors tension. Vérifier ce chemin avant toute extension à ces commandes.

## Références comparées

La [révision de fabrication 57541fa9](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_psci.c#L310-L506) et le [développement 9cd80ac6](https://github.com/paulsmir/m1n1_windows/blob/9cd80ac652ac404e92ae279deeaec8c629d7d184/src/hv_psci.c) ne sélectionnent pas le T6040. Le fichier PSCI est sous MIT ou BSD-3-Clause. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d et les [douze références de veille](upstream-refs.txt) sont inchangés.

La branche expérimentale 896c1cba corrige le [refus des MPIDR inconnus](https://github.com/paulsmir/m1n1_windows/commit/c4a1d45f9f45fbf88d35d1202f05209877ed6283) et les [retours SMC](https://github.com/paulsmir/m1n1_windows/commit/b26a58e94f224547b509a1586dff85cedda739f1). Son [test J313](https://github.com/paulsmir/m1n1_windows/blob/896c1cba5723694f5f20952a03e8a2bed79a55ca/tests/hv_psci_mpidr_test.c) couvre les cases vides et son [algorithme](https://github.com/paulsmir/m1n1_windows/blob/896c1cba5723694f5f20952a03e8a2bed79a55ca/src/hv_psci_mpidr.c) compare les 16 bits bas. Le profil J614s vérifie aussi Aff2 et Aff3, en accord avec les MPIDR synthétiques du vGIC. Voir également le [guide de portage de Trusted Firmware-A](https://trustedfirmware-a.readthedocs.io/en/latest/porting-guide.html) sur la conversion d’une affinité en indice linéaire.

Deux compilations indépendantes concordent avec les [empreintes](t6040-stop.sha256). Les [tests reproductibles](../TESTS.md#psci-el2) utilisent les positions de fonctions propres à cette image. Les témoins t6040-lab et J313 sont conservés.
