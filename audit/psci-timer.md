# Démarrage PSCI et minuteurs en charge · 23 décembre 2026

**Douze résultats exacts après 181,00 s de calcul en émulation.** Dans une seule exécution, Mu a demandé le démarrage des onze secondaires, le vGIC a livré 48 204 interruptions de minuteur et le shell UEFI a repris. Les douze compteurs de calcul et les douze compteurs d’interruptions ont avancé à chacun des 180 intervalles. L’intervalle le plus long entre deux mesures est de 1,01 s.

## Ce que le banc vérifie

1. Le [profil minuteur](interrupts.md#hv-timer) exécute `hv_init` puis `hv_start` sur le primaire. La [sonde de Mu](../port/psci_probe.c) utilise la bibliothèque ArmSmcLib. Elle effectue 17 contrôles initiaux, 11 appels `CPU_ON`, 11 lectures `AFFINITY_INFO` à l’état `ON_PENDING` puis 11 lectures finales à l’état `ON`. Les 50 appels passent par le vecteur synchrone EL2 et le code PSCI compilé de m1n1.
2. Chaque secondaire consomme les commandes dans la mémoire commune. Il exécute `hv_init_secondary`, `hv_enter_secondary` et `ERET` avant d’écrire sa confirmation. Contrairement au [test de simultanéité](../tests/test_hv_timer.py), le banc ne préremplit ni le masque des CPU démarrés ni les autorisations finales. Les appels du primaire sont successifs et les onze entrées se poursuivent en parallèle. Le primaire a effectué 68 passages dans sa boucle d’attente. La lecture de CNTPCT par `ob_now` reste active pendant l’admission.
3. Le CPU 0 reçoit son premier PPI pendant l’attente. Les onze sondes secondaires programment leur propre vecteur EL1h et CNTP dans leurs [pages réservées](../port/mu_load.S). Le [test](../tests/test_psci_timer.py) suit sur chaque cœur la FIQ, le vecteur invité, la lecture IAR et l’écriture EOIR du PPI 17. Il contrôle l’échéance, le cœur cible, le bit VI et la libération des registres de liste. Les compteurs écrits en EL1 sur les secondaires doivent correspondre aux EOIR observés.
4. La mesure commence après le premier lot de calcul sur chaque cœur. Le moniteur lit la mémoire commune au retour des interruptions du primaire. Le signal d’arrêt est donné après au moins 180 secondes. Pour chaque page d’adresse `p`, la somme finale doit valoir `p + n(n+1)/2` modulo 2⁶⁴, avec `n` égal à 4 096 fois le nombre de lots. Le test vérifie les domaines PSCI actifs, les verrous, les douze réservations de pile, les tables ACPI et le retour de la sonde au shell.

## Mesures

| CPU invité | Emplacement hôte simulé | Lots de 4 096 itérations | PPI 17 acquittés |
|---:|---:|---:|---:|
| 0 | 0 | 363 843 | 18 100 |
| 1 | 1 | 40 810 | 2 802 |
| 2 | 2 | 40 797 | 2 748 |
| 3 | 3 | 40 797 | 2 741 |
| 4 | 4 | 40 814 | 2 774 |
| 5 | 5 | 40 734 | 2 766 |
| 6 | 6 | 40 728 | 2 805 |
| 7 | 7 | 40 680 | 2 801 |
| 8 | 10 | 40 816 | 2 764 |
| 9 | 11 | 40 999 | 2 633 |
| 10 | 12 | 41 029 | 2 626 |
| 11 | 13 | 40 880 | 2 644 |

Total de 3 329 748 992 itérations. Les interruptions sont comptées depuis leur activation jusqu’à l’arrêt, y compris pendant l’admission. Le primaire utilise le pilote de Mu. Chaque secondaire demande une nouvelle échéance relative de 20 ms et fait une pause hôte de 250 ms entre deux tranches de deux millions d’instructions. Les échéances ne sont pas rejouées une par une pendant ces pauses. Cette mesure démontre une progression régulière sous charge cadencée. Elle ne mesure ni la fréquence maximale ni la latence sur le M4 Pro.

## Diagnostic et limites

- La première boucle de calcul restait dans les blocs liés du traducteur TCG. Le primaire progressait sans repasser par la comparaison du minuteur. Une instruction ISB seule n’a pas résolu le problème. Le [profil Unicorn](../scripts/uc_el2.py) empêche la création de nouvelles liaisons directes dans la boucle EL1 lorsque le budget du minuteur est actif. Les anciennes copies du profil sont reconnues par le script de construction.
- Le retour SMC utilise deux lectures EL02 que le moteur ne reconnaît pas. Le banc les redirige vers les contrôles physique et virtuel correspondants. Il simule encore le registre Apple de routage FIQ, GXF, la signalisation SMP et la préparation de la MMU hôte. Comme dans le [test des onze entrées](mu-active.md), le banc sérialise la seule instruction LDSETAL de publication du masque. Le test ne valide pas les caches matériels.
- Le journal du FD de référence contient déjà `start failed: 00000001` pour AcpiPlatformDxe avant le lancement de la sonde. Après publication des tables, [ce pilote](https://github.com/paulsmir/apple_silicon_platforms_mu/blob/4ce521db34e2af49f22d3a2dd0e0004a40fad680/Silicon/Apple/AppleSiliconPkg/Drivers/AcpiPlatformDxe/AcpiPlatform.c) demande son déchargement avec `EFI_REQUEST_UNLOAD_IMAGE`. Le contrôle n’accepte que ce message connu avant la sonde. Tout échec de démarrage signalé après son marqueur est refusé.
- À tester ensuite, la perte d’une interruption pendant la charge, un cœur qui cesse de réarmer son minuteur, le retrait d’une cible et le SPI concurrent pendant ce même parcours. Le FD reste dérivé du J313. Aucun déploiement matériel.

## Comparaisons et dépendances

Les douze références amont sont restées stables après une seconde vérification de la référence Linux Asahi. La [comparaison m1n1](https://github.com/paulsmir/m1n1_windows/compare/57541fa9930776f68beefdf5470b7ac2a25faf73...896c1cba5723694f5f20952a03e8a2bed79a55ca) justifie de distinguer la branche de développement de la révision de fabrication. Le banc réutilise [les empreintes m1n1](t6040-timer.sha256), Mu 4ce521db, les mêmes gitlinks et Unicorn 2.1.4. Les licences restent celles du [profil précédent](interrupts.md#hv-timer).

Les [tests de minuteur KVM de Linux](https://github.com/torvalds/linux/blob/204d9a62039b78714199e4e77b03d07618af1f3e/tools/testing/selftests/kvm/arm64/arch_timer.c) comparent les échéances et les interruptions par vCPU pour TVAL et CVAL. Les [tests PSCI de kvm-unit-tests](https://github.com/kvm-unit-tests/kvm-unit-tests/blob/e1cac567e28134673e623652a6123dc3ebd23dde/arm/psci.c) synchronisent plusieurs demandeurs sur la même cible. Ici Mu vise onze cibles distinctes et les contrôles portent sur leur progression commune. Lecture comparative uniquement, sans incorporation de code GPL-2.0-only ou LGPL-2.0.
