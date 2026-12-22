# De l’entrée de hv_start au shell UEFI · 22 décembre 2026

## Ce que le banc exécute

Le [douzième scénario Mu](../scripts/mu_start.py) lance le code de [hv_start](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c#L422-L506) à l’offset 0x18518 de [m1n1.bin](t6040-stop.sha256). X0 contient l’adresse du firmware et X1 désigne quatre arguments en RAM. Le [scénario précédent](mu-handoff.md) entrait à 0x187f0 avec X21 et X22 déjà préparés. Le nouveau contrôle place des valeurs sentinelles dans ces deux registres lors d’un essai isolé.

1. m1n1 remet à zéro les indicateurs de sortie et de démarrage, marque le CPU 0 et installe les vecteurs. Il vérifie la politique WFI, mémorise les paramètres de traduction et initialise les registres de liste du contrôleur virtuel.
2. Le code programme le minuteur simulé, sélectionne le CPU courant et écrit son bit dans le masque invité, initialement nul. Les instructions de lecture et d’écriture simulées sont vérifiées par adresse et par opcode.
3. Le dernier appel à hv_map_hw publie l’arbre matériel Apple (ADT) de l’hôte dans l’espace invité. Le banc contrôle les arguments. Le code compilé vérifie le résultat et les descripteurs de traduction avant le transfert.
4. [hv_enter_guest](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_asm.S#L156-L190) sauvegarde la pile EL2. Les deux fonctions occupent respectivement 0x50 et 0x70 octets de pile. ERET transfère l’exécution à Mu en EL1h. Le banc vérifie l’adresse, le niveau, la pile et les arguments à la première instruction.
5. Le [test de restauration](mu-stop.md) provoque une faute de lecture dans PrePi et un échec transitoire de publication. Après la seconde tentative sous verrou, Mu reprend la lecture. Le shell lance la sonde ACPI, puis affiche de nouveau son invite. Les douze réservations CPU et les tables publiées sont contrôlées dans la même exécution.

## Deux arbres matériels distincts

| Objet synthétique | Adresse invitée | Destination dans la mémoire émulée |
|---|---|---|
| ADT de m1n1 | 0x5300000000 | Deux pages de 16 Kio à partir de 0x844000000 |
| Première page de l’ADT de Mu | 0x851000000 | Absente au transfert, puis rétablie à 0x840000000 |

La [base de l’ADT hôte](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/smp.h#L29) dépend du modèle de puce. Le banc vérifie l’arrondi de taille, les deux pages voisines absentes et l’absence de traduction directe vers le stockage hôte. Un [microprogramme ARM64](../tests/test_mu_start.py) remplace Mu en RAM pour un essai séparé. Il lit le début de chaque page et les huit derniers octets depuis EL1. Le démarrage complet utilise le FD vérifié et contrôle que la fenêtre hôte reste intacte après la reprise de Mu.

## Défaut reproduit et adaptation du vGIC

Le premier essai sans initialisation du contrôleur virtuel a échoué au retour de l’exception de PrePi. La routine de lecture des autorisations d’interruption accédait à l’offset 0xc4 depuis un pointeur de redistributeur nul. Le [sélecteur de puce](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vgic.c#L2372-L2469) ne configure pas le T6040. Le [profil compilé](mu-init.md) définit les trois bases expérimentales 42 bits et douze emplacements logiques compacts. Le banc fournit les [affinités synthétiques](topology.md) aux emplacements hôtes. Il exécute les fonctions compilées hv_vgicv3_init et init_vgic_irq_queues avec une réserve mémoire émulée.

Les contrôles portent sur les trois plages du journal de traduction, les douze GICR_TYPER, le dernier redistributeur et les huit registres de liste du CPU 0. Le banc conserve le plan 36 bits du FD Mu pour les accès du firmware. Les interruptions du shell sont encore injectées par le [banc UART](mu-uart.md). Ce résultat ne démontre ni le routage des interruptions vers Mu par le vGIC 42 bits, ni le démarrage des douze cœurs.

## Limites du transfert

- Le [client assisté](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/proxyclient/m1n1/hv/__init__.py#L2527) sert de référence pour l’appel. Le banc exécute séparément quelques fonctions de [hv_init](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c#L209-L378), dont la préparation des tables, du vGIC et du délai de démarrage. Il prépare les données de démarrage et le registre HCR_EL2. iBoot, le démarrage matériel de m1n1, GXF, PSCI et l’initialisation complète de hv_init restent hors de ce scénario. Le [scénario suivant](mu-init.md) entre dans hv_init avec des services de plateforme simulés.
- Certains registres Apple sont simulés avec des valeurs nulles. Le vGIC annonce huit registres de liste libres. Les écritures du minuteur sont observées, sans simulation de leur échéance. Le modèle de processeur reste celui du [banc synchrone](mu-sync.md).
- Le code amont appelle hv_enter_guest sans tester le retour de hv_map_hw. Dans le profil t6040-stop, la [vérification intégrée](../port/start_adt.h) déclenche la quarantaine avant le transfert en cas d’erreur.

## Comparaisons

La construction MIT 57541fa9 et les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d sont inchangés. Le [changement 8229266f](https://github.com/paulsmir/m1n1_windows/commit/8229266f668734338d0c86be077bb7e58db10b24) et le [test WFI/WFE](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_wfx_policy_test.c) justifient le contrôle du bit 13 de HCR_EL2. Le [test des redistributeurs](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_vgic_redist_test.c) complète le contrôle des affinités.

[NT-for-ASi](https://github.com/NT-for-ASi/m1n1_windows/blob/6dcca4760cd5b1634f3b52f8f741322d6866d991/src/hv.c#L159-L218) publie aussi l’ADT avant le transfert. [Asahi](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/hv/hv.c#L219-L280) utilise hv_enter_guest sans cet appel de publication. Le [développement 9cd80ac6](https://github.com/paulsmir/m1n1_windows/blob/9cd80ac652ac404e92ae279deeaec8c629d7d184/src/hv_vgic.c#L2428) garde le cas T6040 commenté. Les [douze références de veille](upstream-refs.txt) ont été vérifiées sur GitHub. Les essais eux-mêmes restent hors ligne.
