# Mu et les exceptions synchrones de m1n1 · 22 décembre 2026

## Ce qui s’exécute

Le neuvième démarrage Mu conserve l’appel à hv_exc_sync depuis le vecteur synchrone EL2. Le [banc](../scripts/mu_sync.py) exécute la sauvegarde du contexte, les contrôles des voies rapides, la prise du verrou global, le traitement de la faute, la libération du verrou et le retour par ERET. Il restaure la page ADT et déplace la page des paramètres de démarrage comme dans [l’essai précédent](mu-remap.md). Le shell charge la sonde EFI sur commande série et revient à son invite.

La [réparation ciblée](../port/el2_retry.c) reste ajoutée par le banc. Dans la copie RAM du binaire contrôlé par [empreinte](t6040-lab.sha256), le seul branchement remplacé est l’appel à hv_handle_dabort à l’offset 0x1ffb4. L’appel au gestionnaire synchrone à 0x78b4 et l’instruction PAN à 0x78a4 restent intacts. Le programme contrôle les trois instructions avant de modifier sa copie. Les fichiers m1n1 et Mu sur disque ne changent pas.

## Comparaison des essais

| Cas | Observation | Fin du contrôle |
|---|---|---|
| m1n1 sans réparation, page ADT absente | hv_handle_dabort signale un échec. hv_exc_sync transfère le contexte à hv_exc_proxy. | Arrêt à l’entrée du proxy. |
| m1n1 sans réparation, page présente sans permission | L’entrée matérielle existe. Le gestionnaire réessaie sans modifier les permissions. La même faute revient au même PC avec le même syndrome. | Arrêt à la deuxième entrée dans hv_exc_sync. |
| Réparation active, faute de traduction attendue | La page est restaurée sous le verrou. hv_handle_dabort retrouve une traduction matérielle et prépare une reprise. | Lecture réussie, puis shell, sonde et retour au shell. |
| Réparation active, permission refusée, écriture, autre page ou reprise déjà effectuée | Le contrôle renvoie un échec au répartiteur de m1n1. Aucun des deux descripteurs surveillés ne change. | Arrêt à l’entrée du proxy, sans second essai. |

Les refus ne valident pas une récupération autonome. Le banc arrête la VM avant l’exécution du proxy, alors que le verrou est encore pris. Le témoin sans réparation établit deux fautes successives. Il ne laisse pas tourner la VM indéfiniment. Le contrôle de reprise déjà effectuée initialise explicitement l’état à terminé.

## Comment la reprise est vérifiée

- À l’entrée, le CPU 0 est marqué dans l’invité et le verrou est libre. Pendant la réparation et le traitement de l’exception, le bit invité est effacé, le CPU 0 détient le verrou une seule fois et les compteurs simulés sont désactivés.
- Le code compare SPSR, ELR, ESR et FAR du [contexte sauvegardé](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/exception.h) aux valeurs du processeur émulé. Il conserve les contrôles de l’instruction, de l’adresse, du syndrome et des traductions. L’édition de liens place explicitement la fonction d’entrée en tête du code, même quand Clang émet une fonction auxiliaire distincte.
- Pour cette instruction à 0x8510c5834, [hv_handle_dabort](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vm.c#L1295-L1330) ramène ELR à 0x8510c5830 dans le contexte. [hv_exc_sync](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_exc.c#L2178-L2244) avance ensuite ELR de quatre octets. L’adresse finale est celle de la lecture interrompue.
- À la sortie, le CPU 0 est de nouveau marqué dans l’invité, le verrou est libre et le masque des compteurs est restauré. Les registres généraux, SP et PSTATE sont comparés en mémoire avant et après l’exception. La valeur de la lecture et la destination des accès suivants sont vérifiées séparément.

## Adaptations et limites

Le scénario utilise le modèle ARM64 MAX d’Unicorn 2.1.4 avec PAN et les instructions atomiques LSE. Les anciens scénarios gardent leur Cortex-A57. Le banc programme VPIDR_EL2 pour présenter à Mu le même MIDR A57 (0x411fd070). Avec l’identifiant MAX par défaut (0x000f0510), le [pilote DART de Mu](https://github.com/paulsmir/apple_silicon_platforms_mu/blob/4ce521db34e2af49f22d3a2dd0e0004a40fad680/Silicon/Apple/AppleSiliconPkg/Drivers/AppleDartIoMmuDxe/AppleDartIoMmuDxe.c#L352-L360) s’arrête sur son contrôle du fabricant. L’identifiant virtuel ne prouve aucune compatibilité DART ou Apple.

Le moteur conserve le [routage EL2 local](mu-retry.md). Le banc intercepte douze instructions système d’EL2 identifiées par leur adresse et leur opcode. Il lit SCTLR_EL1 pour l’alias SCTLR_EL12, fournit des minuteurs au repos pendant cette exception et simule le compteur de performance Apple et le masque FIQ du minuteur. Il neutralise les sorties debug_printf et iodev_console_kick de m1n1. La console UART de Mu reste active. Aucun test de contention, de minuteur Apple réel, de démarrage physique ou de Windows.

## Références comparées

La révision de fabrication 57541fa9 utilise les sources MIT de m1n1. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d ne changent pas. Le [changement 6feceef2](https://github.com/paulsmir/m1n1_windows/commit/6feceef2b0a845f73bc2daaf4bd1c4bfb693e601) prévoit la reprise d’une faute après un changement concurrent de traduction. Le [changement 00601869](https://github.com/paulsmir/m1n1_windows/commit/00601869fcd7fe6edc7a8cc53d256a442d55f790) et le [test d’exceptions amont](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_exception_lower_test.c) concernent notamment les exceptions BRK et la sélection du vecteur invité. Les tests ajoutés ici suivent les exceptions de données.

Les chemins de [NT-for-ASi](https://github.com/NT-for-ASi/m1n1_windows/blob/6dcca4760cd5b1634f3b52f8f741322d6866d991/src/hv_exc.c) et [Asahi](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/hv/hv_exc.c) appellent aussi hv_handle_dabort. Ils ont servi à la comparaison uniquement. Les [douze références de veille](upstream-refs.txt) concordent via GitHub après un échec de résolution DNS locale. Les [exemples ARM64 d’Unicorn](https://github.com/unicorn-engine/unicorn/blob/2.1.4/samples/sample_arm64.c) illustrent les interceptions MRS et MSR. Le banc limite les interceptions aux emplacements du chemin étudié.
