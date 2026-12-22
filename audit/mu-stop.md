# Reprise compilée et arrêt de Mu sur refus · 22 décembre 2026

## Périmètre

Le [profil optionnel](../scripts/reference.sh) `t6040-stop` dérive de la même révision que `t6040-lab`. Le [correctif](../port/el2_stop.patch) ajoute le [traitement de laboratoire](../port/el2_stop.h) dans hv_exc.c et réserve une section aux fonctions ajoutées dans les deux scripts de liaison. La [réparation](../port/el2_retry.c) utilise les champs de struct exc_info de m1n1. Les profils antérieurs restent disponibles comme témoins.

Deux extractions et compilations séparées ont produit les mêmes [empreintes](t6040-stop.sha256) pour m1n1.bin et m1n1.macho. Le [banc](../scripts/mu_stop.py) vérifie m1n1.bin, utilise les bornes de relocalisation propres au profil, puis protège les 0x78000 premiers octets en lecture et exécution. Il compare cette zone après installation et à la fin de chaque parcours actif. Le branchement à 0x1ffb4 cible déjà la fonction à 0x769ac. Le banc écrit 1 dans ob_lab_armed pour restaurer puis arrêter, ou 2 pour permettre une nouvelle tentative après restauration. La valeur initiale 0 conserve le gestionnaire amont.

## Traitement en EL2

- **Reprise unique.** La lecture ADT attendue de PrePi déclenche le remplacement de boot_args puis le rétablissement de l’ADT. Le retour suit le [parcours de hv_exc_sync](mu-sync.md). Mu relit la bonne valeur, atteint le shell, exécute la sonde ACPI et revient à son invite.
- **Arrêt terminal.** Après un refus définitif, le gestionnaire masque les exceptions et publie le drapeau de quarantaine sous le verrou global. Il restaure les compteurs simulés et écrit CNTVOFF_EL2, puis libère le verrou avant d’appeler hv_quarantine_guest. Une sortie normale par hv_exc_exit réinscrirait le CPU dans le masque invité. La quarantaine suspend le chien de garde et conduit le CPU à la boucle WFE.

Les [tests](../tests/test_mu_stop.py) observent le verrou au moment de sa libération et après celle-ci, le masque invité nul, le bit de présence en quarantaine du CPU 0 et les exceptions masquées en EL2h. Ils s’arrêtent à l’instruction WFE. Deux essais dirigés partant ensuite de hv_enter_guest et de _hv_return reviennent au même point. Aucun proxy ne participe à cet arrêt. Le témoin sans activation s’arrête à l’entrée du proxy pour une page absente.

## Pannes provoquées

Le vrai PrePi du FD de laboratoire lit une page présente sans permission de lecture. Le syndrome 0x9389000f conduit à l’arrêt dès le premier passage. Dans les autres essais, de petites séquences ARM64 provoquent notamment une seconde faute après une première reprise réussie.

Pour isoler les trois étapes de pagination, le banc rend l’argument physique non aligné à l’entrée de [hv_window_map_page](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vm.c#L439-L465). La fonction compilée refuse elle-même la demande. Les pages physiques surveillées restent intactes.

## Restauration sous verrou

La [première version](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/9a38aa76593496b673d04a9a60cf416416f74af2/audit/mu-stop.md) laissait parfois boot_args absent ou redirigé. Le [traitement actuel](../port/el2_restore.h) rétablit l’état des deux entrées au début du traitement de la faute. À cet instant, boot_args pointe sur sa page d’origine et l’entrée ADT est vide. Le [contrôle des entrées brutes](../port/el2_slot.h) distingue un zéro d’une entrée invalide non nulle ou d’une table absente. Il suppose des adresses de 44 bits et des pages de 16 Kio.

| Appel refusé | État de boot_args à corriger | Action sous verrou | Invalidations cumulées avant une éventuelle nouvelle tentative |
|---|---|---|---|
| Retrait de la page | Ancienne page | Vérifier les deux entrées | 0 |
| Publication de la nouvelle page | Absente | Rétablir l’ancienne et synchroniser | 1 |
| Rétablissement de l’ADT | Nouvelle page | Retirer, invalider puis rétablir l’ancienne et synchroniser | 2 |

Si le contrôle final de l’ADT ou hv_handle_dabort échoue après publication, le code retire aussi l’ADT, invalide sa traduction et rétablit boot_args. Ces deux refus sont testés en simulant un retour négatif de la fonction concernée. Les codes 8, 10, 11 et 12 distinguent respectivement un échec de pagination restauré, une restauration incomplète, une vérification négative et un rejet tardif du gestionnaire.

Seul le mode 2 autorise une seconde tentative après un refus de l’API de pagination et une restauration vérifiée. Le [onzième démarrage](../scripts/mu_recover.py) provoque un échec de publication ADT pendant PrePi. Le banc suit le retrait de la nouvelle page, l’invalidation, le retour à l’ancienne et la deuxième tentative. La lecture invitée est rejouée une seule fois après ERET. Mu utilise ensuite la nouvelle page, lance la sonde ACPI et revient au shell.

Le [test de panne persistante](../tests/test_mu_stop.py) croise les trois points de panne sur les deux tentatives. Chaque combinaison vérifie les deux descripteurs avant la seconde tentative et à l’arrêt. Une restauration qui échoue, un descripteur inattendu, un refus de permission ou une seconde exception invitée conduisent à la quarantaine. Le banc observe les instructions TLBI et les lectures avant et après ERET. Il ne fait aucune lecture EL1 pendant la restauration intermédiaire.

## Limites

Les essais ne couvrent ni les interruptions concurrentes, ni plusieurs cœurs, ni une panne matérielle. L’attente prolongée et le réveil physique du CPU ne sont pas simulés. Le modèle MAX, le MIDR virtuel, le routage local EL2 et les adaptations des registres du [banc précédent](mu-sync.md) subsistent. Deux accès PMCR supplémentaires sont simulés sur le chemin d’arrêt.

## Travaux comparés

La révision MIT [57541fa9](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c#L1517-L1532) contient déjà la quarantaine issue du [travail sur le stockage](https://github.com/paulsmir/m1n1_windows/commit/22099426466813f702795338e6498000f4bc1810). Les [contrôles assembleur](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_asm.S#L82-L163) protègent les deux voies d’entrée. Le [test amont NVMe](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/nvme_prp_quarantine_test.py) ne couvre pas le déverrouillage après une faute de PrePi. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d sont inchangés.

Les témoins [NT-for-ASi](https://github.com/NT-for-ASi/m1n1_windows/blob/6dcca4760cd5b1634f3b52f8f741322d6866d991/src/hv.c) et [Asahi](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/hv/hv.c) ont été comparés sur leurs chemins de sortie. La [gestion PSCI de KVM](https://github.com/torvalds/linux/blob/master/arch/arm64/kvm/psci.c) concerne l’alimentation virtuelle du CPU. Seul le mécanisme de quarantaine de la révision de fabrication est réutilisé. Après échec DNS local de la veille, les [douze références](upstream-refs.txt) ont été contrôlées via GitHub. Elles concordaient au moment de la vérification.

La [fenêtre AGX du commit fc59c8cb](https://github.com/paulsmir/m1n1_windows/commit/fc59c8cbd6960b65ea1927e56d624909db8ceb16) fournit les primitives utilisées. Le [code amont](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_agx_pool_window.c#L93-L111) retire les pages ajoutées en cas d’échec partiel. Son [test](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_agx_pool_window_test.c#L157-L168) vérifie notamment l’invalidation simulée. Pour Mu, il faut aussi republier une ancienne page et vérifier chaque retour. La [tête de développement 9cd80ac6](https://github.com/paulsmir/m1n1_windows/blob/9cd80ac652ac404e92ae279deeaec8c629d7d184/src/hv_vm.c) ne contient pas hv_window_map_page. La fabrication reste sur 57541fa9 avec les mêmes gitlinks et la même licence.
