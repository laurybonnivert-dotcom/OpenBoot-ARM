# Reprise d’une lecture de Mu après une faute mémoire · 22 décembre 2026

## Ce que montre le banc

Le septième démarrage Mu reprend le [plan mémoire du banc de second niveau](mu-stage2.md). Une fois la table de niveau 3 construite, le banc retire la première page de l’arbre matériel Apple (ADT) avant le transfert. La copie à l’adresse d’origine est vide. Lors du démarrage, PrePi essaie de lire cette page. Le CPU émulé lève une exception de données, entre en EL2, puis revient en EL1h à la même instruction. La lecture aboutit et la commande UART lance la sonde EFI. La sonde vérifie les douze entrées GICC et rend la main au shell.

| Étape | Observation contrôlée |
|---|---|
| Lecture de PrePi | LDR W9,[X0] à 0x8510c5834, X0 = 0x851000000 |
| Exception | VBAR_EL2 + 0x400, puis sauvegarde par _hv_entry |
| Diagnostic | ESR_EL2 = 0x93890007, lecture de 32 bits, traduction L3 absente, FAR et HPFAR cohérents avec la page ADT |
| Réparation | hv_window_map_page remet la page de 16 Kio à l’adresse physique émulée 0x840000000 |
| Synchronisation | hv_window_sync(true) exécute les barrières et TLBI VMALLS12E1IS. hv_stage2_get_leaf relit le descripteur attendu |
| Reprise | _hv_return et ERET restaurent X0 à X30, SP et PSTATE. Le banc compare ces valeurs en mémoire et ne les journalise pas |
| Instruction suivante | X9 contient le premier mot de la copie déplacée. L’adresse de reprise n’a pas été avancée artificiellement |

Le [gestionnaire C du banc](../port/el2_retry.c) est lié en AArch64 sans bibliothèque à 0x2500000. Il vérifie aussi le mode d’origine, l’opcode et l’absence de traduction. Une seule réparation est autorisée. Un refus laisse un code d’état puis arrête l’émulation par une instruction de piège. Le test à deux fautes vérifie le mot lu dans la sauvegarde du second passage et la persistance de la page voisine absente. Un autre test retire les permissions S2AP d’une page présente et vérifie que le descripteur reste inchangé.

## Adaptations dans le simulateur

- La [boucle d’Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/accel/tcg/cpu-exec.c) livre normalement ces exceptions aux rappels du banc. Une [variante isolée](../scripts/uc_el2.py) appelle le traitement AArch64 interne quand une exception de données part d’EL1 vers EL2 avec VM actif et VBAR_EL2 non nul. La [variante PSCI](mu-smc.md) ajoute le traitement de SMC #0. Les autres cas conservent le chemin ordinaire. Le [traitement de traduction](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/target/arm/tlb_helper.c) et [l’entrée en exception](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/target/arm/helper.c) restent ceux de l’émulateur. Pendant le démarrage Mu, Python ne fabrique pas le syndrome et ne repositionne pas le PC pour reprendre la lecture.
- Le script vérifie les empreintes de l’archive et du fichier à adapter. La variante est construite dans cache/uc-el2, séparément de cache/uc-lab. Le moteur Unicorn est sous GPLv2 et le fichier de boucle concerné sous LGPL 2.1 ou ultérieure. Aucun binaire ni arbre tiers n’est redistribué ici.
- Le [banc Python](../scripts/mu_retry.py) vérifie le [binaire de référence](t6040-lab.sha256) et les deux instructions remplacées uniquement dans sa copie RAM. Le Cortex-A57 émulé ne possède pas PAN. Le banc adapte MSR PAN,#0 en NOP dans _v_hv_sync par analogie avec [pan_fixup](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/startup.c), qui traite d’autres vecteurs. Le second changement redirige l’appel à [hv_exc_sync](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_exc.c) vers le gestionnaire du banc. Les images m1n1 et Mu sur disque restent intactes.

## Choix des sources et limites

Le [vecteur et le retour](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_asm.S) et les [fonctions de pagination](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vm.c) proviennent de la révision de fabrication 57541fa9 sous MIT. L’historique inclut fc59c8cb pour les fenêtres et 22099426 pour la quarantaine. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d restent inchangés. Le [test amont des exceptions](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_exception_lower_test.c) complète l’observation en émulation. La variante [NT-for-ASi 6dcca476](https://github.com/NT-for-ASi/m1n1_windows/blob/6dcca4760cd5b1634f3b52f8f741322d6866d991/src/hv_asm.S) conserve ce découpage. [Asahi 1c6e5d89](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/hv/hv_asm.S) passe par _hv_gexit. Ces branches servent à la comparaison. Les [douze références de veille](upstream-refs.txt) ont été contrôlées via GitHub après un échec DNS local.

La reprise est spécifique à ce FD UART, à cette instruction et à une traduction absente avant le premier accès. Le test ne mesure pas l’éviction d’une traduction déjà utilisée. Il reste à tester le traitement complet de m1n1, les changements de traduction à chaud et le fonctionnement multicœur. Le profil de repli J313 conserve ses périphériques synthétiques. Aucun essai Windows ni démarrage du M4 Pro.
