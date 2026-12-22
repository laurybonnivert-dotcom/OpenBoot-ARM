# Traduction mémoire de second niveau · 22 décembre 2026

## Résultat en laboratoire

Le [transfert assisté](mu-handoff.md) garde son scénario témoin avec HCR_EL2.VM à zéro. Un sixième démarrage exécute Mu avec le bit VM à un. Le même binaire m1n1 T6040 construit les tables dans la RAM émulée. Le Cortex-A57 virtuel les utilise entre l'entrée dans Mu et le retour au shell après la sonde ACPI.

Le banc vérifie trois observations indépendantes.

- Une paire d’instructions ARM64 lit un mot à l’adresse invitée 0x100000 et le recopie huit octets plus loin. Quand VM vaut un, seule la page à 0x8a0100000 reçoit la copie. Quand VM vaut zéro, seule celle à 0x100000 change.
- Les pages voisines ont de la mémoire dans Unicorn mais restent absentes des tables de ce test. Une lecture ou une écriture hors plage provoque l’exception de données 4 au PC attendu. Une tentative d’exécution provoque l’exception de prélecture 3. Ces numéros sont ceux d’Unicorn. Les tests observent la faute sans simuler sa récupération par m1n1.
- Le démarrage de Mu utilise un arbre matériel synthétique dont la première page a été déplacée puis effacée à l’emplacement initial. Les douze réservations CPU, les tables ACPI et la sonde interactive sont vérifiées dans la même exécution. Le dernier bloc de la fenêtre basse, initialement nul, contient des données au retour.

## Plan d’essai

| Région | Adresse physique invitée (IPA) | Adresse physique émulée (PA) | Taille |
|---|---|---|---|
| RAM du profil J313 | 0x850000000 | 0x850000000 | 0x1b0000000 |
| Fenêtre basse | 0x100000 | 0x8a0100000 | 0x3ff00000 |
| Dernier bloc de cette fenêtre | 0x3e000000 | 0x8de000000 | 32 Mio |
| Première page ADT, exception au plan RAM | 0x851000000 | 0x840000000 | 16 Kio |

Le banc appelle neuf fois hv_map_hw. Il configure la RAM, la fenêtre basse, six plages de périphériques simulés et la page ADT. La dernière opération scinde un bloc de 32 Mio en pages de 16 Kio. Les adresses adjacentes gardent leur traduction initiale. La topologie physique reste clairsemée dans Unicorn. Pour la fenêtre basse, seul le dernier bloc dispose d’une mémoire de stockage. Le banc couvre les accès effectués par le firmware de référence.

Le registre VTCR_EL2 lu après hv_pt_init vaut 0x4b594 sur ce modèle de CPU (44 bits, départ L1). VTTBR_EL2 désigne la première page de la réserve de tables à 0x2000000. La valeur est propre à ce banc. Les limites de la réserve, les registres et le nombre d’opérations sont vérifiés. Les deux services remplacés durant la construction sont memalign pour les seules tables et debug_printf pour la sortie de m1n1. Leurs interceptions sont retirées avant le passage à Mu.

## Sources et différences observées

- La [révision de fabrication 57541fa9](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vm.c) apporte hv_pt_init, hv_map_hw, hv_stage2_get_leaf et hv_ipa_to_pa. Le banc réutilise les instructions du [binaire vérifié](t6040-lab.sha256). Les sources concernées sont sous licence MIT. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d ne changent pas. Les commits 39bd5e65 et 898f6349 documentent le journal et sa capacité. L’expérience VMID 1 de 44797ef5 reste désactivée.
- Les [tests du journal](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_stage2_state_test.c) enregistrent des valeurs fournies par le test. Le [test IPA vers PA](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_guest_ipa_pa_test.c) simule la résolution. Ici, le banc relève aussi les descripteurs construits et observe les accès ARM64.
- Pour cette révision, le champ pa du journal brut conserve les attributs 0x7fc via PTE_TARGET_MASK_L4. Par exemple, la fenêtre basse y apparaît à 0x8a01007fc. La résolution par hv_ipa_to_pa et le processeur émulé donnent bien 0x8a0100000. Les contrôles distinguent ces deux formats. Toute utilisation de ce journal comme adresse directe doit être revue.
- Les variantes [NT-for-ASi 6dcca476](https://github.com/NT-for-ASi/m1n1_windows/blob/6dcca4760cd5b1634f3b52f8f741322d6866d991/src/hv_vm.c) et [Asahi 1c6e5d89](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/hv/hv_vm.c) emploient également des pages de 16 Kio. Elles ont servi à la comparaison uniquement. Les [douze références de veille](upstream-refs.txt) concordent via l’API GitHub après un échec DNS du script local. Voir aussi le [guide Arm](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/Learn%20the%20Architecture/LearnTheArchitecture-MemoryManagement-101811_0100_00_en.pdf) et la [traduction d’Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/target/arm/helper.c).

## Limites

Le banc prépare encore les registres du processeur et les arguments du démarrage assisté. Il conserve un seul cœur, les périphériques synthétiques et la livraison manuelle des interruptions du minuteur. Il ne valide ni le gestionnaire complet des fautes EL2, ni la mise à jour des tables pendant l’exécution, ni les réservations matérielles du M4 Pro. Aucun système Windows n’a été chargé.
