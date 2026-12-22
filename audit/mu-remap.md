# Changement de traduction pendant le démarrage de Mu · 22 décembre 2026

## Résultat

Un huitième démarrage Mu étend le [test de reprise EL2](mu-retry.md). Pendant que le processeur invité traite les paramètres de démarrage, le gestionnaire de laboratoire redirige une page de 16 Kio déjà lue. L’adresse vue par Mu reste identique. Le test vérifie la destination des lectures, la valeur chargée, les douze réservations mémoire et le retour au shell après la sonde ACPI.

| Observation sur Unicorn 2.1.4 | Invalidation active | Témoin sans invalidation |
|---|---|---|
| Page physique initiale de boot_args | 0x8533e8000 | 0x8533e8000 |
| Page physique indiquée par la table après EL2 | 0x840004000 | 0x840004000 |
| Page effectivement relue par PrePi | 0x840004000 | 0x8533e8000 |
| Base vidéo lue par Mu dans X8 | 0x85f000000 | 0x85f004000 |
| Écriture du test ARM64 isolé | Nouvelle page, ancienne intacte | Ancienne page, nouvelle intacte |

La différence ne se voit pas dans le descripteur final. Sur ce banc, le cache de traduction conserve l’ancienne destination lorsque l’invalidation manque. Ce comportement du témoin dépend de la version de l’émulateur et du maintien de l’entrée en cache.

## Déroulement

1. Le [banc](../scripts/mu_remap.py) scinde un bloc de 32 Mio avant le départ. Il prépare une page de destination hors du plan de RAM invité. Les deux copies des paramètres diffèrent uniquement par l’adresse vidéo, à l’octet 40. Le décalage est contrôlé par le [test de structure](../tests/test_mu_handoff.py).
2. PrePi lit le champ phys_base à l’octet 16. La première lecture de l’arbre matériel Apple provoque ensuite la même faute de traduction que dans le scénario précédent. L’arbre matériel et les paramètres occupent deux pages distinctes.
3. Le [gestionnaire compilé avec REMAP_BOOT_ARGS](../port/el2_retry.c) exige la page de départ attendue, les attributs d’origine et l’absence de traduction directe à l’adresse de destination. Il efface le descripteur, appelle hv_window_sync(true), puis installe la nouvelle page et appelle hv_window_sync(false). La première synchronisation exécute TLBI VMALLS12E1IS entre deux barrières DSB. La seconde publie l’entrée créée. Le banc contrôle les appels et leur ordre. Le test isolé vérifie aussi que le descripteur est nul au moment du TLBI.
4. Le gestionnaire restaure la page de l’arbre matériel. ERET relance la lecture interrompue. PrePi relit phys_base à la même adresse invitée, puis charge la base vidéo à l’offset 0xd6a8 du firmware. Les observations portent sur les adresses physiques des accès et sur la valeur effectivement chargée avant l’instruction suivante.
5. Les [deux essais PrePi](../tests/test_mu_remap.py) s’arrêtent avant le stockage de cette valeur. Le témoin remplace seulement le TLBI par un NOP dans la copie RAM privée du test. Le démarrage jusqu’au shell conserve le TLBI et vérifie que les deux pages de paramètres sont intactes. Les [essais ARM64 isolés](../tests/test_mu_retry.py) ajoutent une écriture et contrôlent les deux descripteurs voisins.

## Sources comparées

- La [révision m1n1 de fabrication 57541fa9](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vm.c) fournit hv_window_map_page, hv_window_sync et hv_stage2_get_leaf dans le [binaire vérifié](t6040-lab.sha256). Les sources concernées sont sous MIT. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d restent inchangés.
- Les changements fc59c8cb, 23d30a32 et fa45bc58 concernent la [fenêtre AGX](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_agx_pool_window.c). Son [test](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_agx_pool_window_test.c) compte les synchronisations simulées. Ici, les instructions m1n1 s’exécutent sur des pages de RAM synthétiques. Aucun accès au GPU.
- Les variantes [NT-for-ASi](https://github.com/NT-for-ASi/m1n1_windows/blob/6dcca4760cd5b1634f3b52f8f741322d6866d991/src/hv_vm.c) et [Asahi](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/hv/hv_vm.c) servent à la comparaison. Les [douze références de veille](upstream-refs.txt) concordent via GitHub après un échec DNS local.
- Le [code KVM arm64 de Linux v6.12](https://github.com/torvalds/linux/blob/v6.12/arch/arm64/kvm/hyp/pgtable.c) sépare le retrait et la création d’une entrée. Les [essais KVM de faute de page](https://github.com/torvalds/linux/blob/v6.12/tools/testing/selftests/kvm/aarch64/page_fault_test.c) distinguent les types d’accès et de faute. Lecture comparative uniquement, aucun code Linux intégré. La [routine d’Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/target/arm/helper.c) associe TLBI VMALLS12E1IS à tlbi_aa64_alle1is_write. La variante EL2 existante reste inchangée.

## Limites

Le test concerne une seule transition prédéfinie, sur un seul cœur Cortex-A57 émulé, avec les tables déjà allouées. Le gestionnaire arrête le banc en cas d’erreur. Il ne garantit ni restauration transactionnelle après une panne intermédiaire, ni cohérence entre plusieurs cœurs. La valeur vidéo sert de marqueur. Elle ne valide aucun écran physique. Le chemin complet de hv_exc_sync, le paquet T6040 et Windows restent à tester.

### Point d’intégration à déboguer

Dans la révision 57541fa9, [hv_handle_dabort](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vm.c#L1295-L1330) renvoie un échec si la traduction est absente. Pour une page déjà traduite matériellement, il soustrait quatre octets à ELR avant de signaler la prise en charge. [hv_exc_sync](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_exc.c#L2178-L2244) avance ensuite ELR de quatre octets dans le cas traité. L’effet combiné est une reprise à la même adresse dans ce second cas. C’est une lecture de code. Il reste à vérifier l’exécution de ce chemin et à distinguer un changement concurrent de traduction d’un défaut de permission persistant, sans introduire de boucle de reprise.
