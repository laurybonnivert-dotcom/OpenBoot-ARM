# Appels PSCI depuis le shell Mu du J614s

Ce relevé concerne le témoin `t6040-stop`. Le profil suivant ajoute la [récupération des blocages dans m1n1](mu-smp-recovery.md).

## Résultats du 22 décembre 2026

Le shell charge la [sonde EFI](../port/psci_probe.c) après le passage par `hv_init`, la reprise de la faute ADT et le contrôle ACPI. Cette application emploie la bibliothèque ArmSmcLib de Mu. L’image FD, le binaire m1n1 et les autres variantes de la sonde restent inchangés. Le [banc](../tests/test_mu_smc.py) exécute deux démarrages indépendants sur une instance Unicorn par essai.

| Événement | Confirmation pendant la sonde | Confirmation après le retour au shell |
|---|---|---|
| Appels SMC observés | 21 | 22 |
| Résultats de `AFFINITY_INFO` après `CPU_ON` | Deux fois ON_PENDING puis ON | Quatre fois ON_PENDING |
| Sortie série | `OB_PSCI_READY` | `OB_PSCI_PENDING` |
| Fin de la sonde | Retour normal au shell | `EFI_TIMEOUT` puis nouvelle invite du shell |
| Première instruction EL1h du CPU 11 | Écriture confirmée avant la troisième réponse | Écriture confirmée après la sortie de l’application |

## Trajet contrôlé

1. La sonde demande la version PSCI 1.1, vérifie les fonctions disponibles et interroge les douze affinités. Elle attend aussi le refus d’une fonction non prise en charge par le profil et d’une affinité inconnue.
2. Chaque `SMC #0` exécuté depuis EL1 aboutit au vecteur synchrone EL2, à `hv_exc_sync`, à `hv_handle_smc` puis à `hv_handle_psci_smc`. Le banc vérifie l’instruction, le syndrome, les quatre premiers arguments, la valeur de retour et l’adresse de reprise après le SMC. Il ne substitue aucune réponse PSCI.
3. La seule demande `CPU_ON` vise le CPU logique 11, affinité `0x10203`, emplacement SMP 13. L’entrée et le contexte utilisent une page de 4 Kio allouée par les services UEFI, au-dessus de 4 Gio. Le [parcours secondaire](mu-secondary.md) exécute les deux commandes, la restauration EL2 puis le passage par ERET. L’ordonnanceur du banc décide quand rendre la main au secondaire.
4. Le statut ON est publié juste avant `hv_enter_guest`. Pour distinguer cet état d’une réelle entrée dans le code invité, la sonde exige aussi une écriture du secondaire à l’offset 16 de la page. Le banc arrête le secondaire juste après cette instruction. Le code et la confirmation résident dans la page réservée, indépendante de la pile et de l’image de la sonde. Elle est conservée jusqu’à la destruction de la VM.

## Pourquoi deux limites d’attente

Avant le retour de `CPU_ON`, le client EFI ne peut pas interroger PSCI. Le [surveillant du banc](../tests/test_mu_secondary.py) interrompt alors l’émulation après 8 192 tours de la même boucle. Trois injections indépendantes distinguent l’absence de réception de `hv_init_secondary`, l’absence de fin de cette fonction et l’absence de réception de `hv_enter_secondary`. La réponse PSCI n’est jamais fabriquée. Les deux premiers cas laissent le masque invité intact. Dans le troisième, le bit du secondaire et `hv_started_cpus` sont déjà positionnés alors que le domaine reste ON_PENDING.

Après le retour de `CPU_ON`, la sonde limite l’attente à quatre consultations. En l’absence de confirmation, elle conserve la page et rend la main sans seconde demande de lancement. L’essai bloqué réactive ensuite le secondaire depuis le banc pour vérifier sa destination après le retour au shell. Les limites choisies pour ces tests ne mesurent aucun délai matériel.

## Limites et suite

Le client est une application UEFI de laboratoire. L’intégration au démarrage natif, au protocole MP Services et à Windows reste à faire. La simulation alterne deux contextes et reproduit la signalisation SMP, certains registres et la MMU hôte du secondaire. Le banc vérifie la première écriture et ne teste pas le réveil après WFE, la maintenance des caches physiques ou la concurrence de douze cœurs. Il reste à traiter dans m1n1 un blocage avant retour, sans réutiliser une pile, une commande ou une page qu’un cœur tardif pourrait encore consulter.

## Références comparées

- [Mu 4ce521db](mu-pre-ans.txt) référence [ArmCallSmc de MU_BASECORE dcb182ec](https://github.com/paulsmir/apple_silicon_platforms_mu/blob/dcb182ecc8a20aaf191cfe97fabd31e21e02af01/MdePkg/Library/ArmSmcLib/AArch64/ArmSmc.S), sous BSD-2-Clause-Patent. Le [script de construction](../scripts/mu_probe.sh) vérifie son empreinte et adapte la déclaration du symbole à Clang COFF. Aucun changement de gitlink ni nouvelle bibliothèque embarquée dans Git.
- Le [gestionnaire de fabrication 57541fa9](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_exc.c) et le [développement 9cd80ac6](https://github.com/paulsmir/m1n1_windows/blob/9cd80ac652ac404e92ae279deeaec8c629d7d184/src/hv_exc.c) diffèrent notamment sur les diagnostics. Les deux distribuent le SMC à PSCI. Les gitlinks artwork et rust-fatfs sont identiques. Le profil de fabrication garde son [adaptation J614s](mu-psci.md) et les [contrôles SMP amont](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/python/test_proxyclient/test_m1n1/test_smp_secondary_launch.py) servent de comparaison.
- [Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/target/arm/op_helper.c) sous GPLv2 produit le syndrome et choisit la cible dans `pre_smc`. L’[adaptation locale](../scripts/uc_el2.py) de la boucle est limitée aux abandons de données déjà pris en charge et au trap SMC AArch64 de syndrome `0x5e000000` avec TSC, VM et VBAR_EL2 actifs. Le témoin `SMC #1` reste sur la voie ordinaire d’Unicorn. Les [douze références de veille](upstream-refs.txt) sont stables.
