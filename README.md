# OpenBoot ARM

OpenBoot ARM vise à démarrer Windows 11 Pro ARM64 indépendamment de macOS sur un **MacBook Pro M4 Pro** (Mac16,8, profil J614sAP, puce T6040, 12 cœurs, 24 Gio).

**22 décembre 2026 · [develop](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/tree/develop) · v0.2 en cours · 200 contrôles réussis**

Le prototype atteint le **shell UEFI en émulation depuis la première instruction de [hv_start](audit/mu-start.md)**. m1n1 prépare le processeur invité, rend son arbre matériel accessible à Mu et passe en EL1 par `ERET`. Mu reprend après la panne mémoire injectée, exécute la sonde ACPI et revient au shell.

Le banc utilise un firmware de laboratoire dérivé du M1 J313 sur **un seul cœur émulé**. Le démarrage physique sur M4 Pro, WinPE et Windows restent à démontrer. Aucun installeur n’est disponible.

[État détaillé](STATUS.md) · [Plan par version](ROADMAP.md) · [Tâches ouvertes](TODO.md) · [Compatibilité](COMPATIBILITY.md) · [Tests](TESTS.md) · [Journal](CHANGELOG.md)

## État actuel

| Composant | Résultat observé | Limite actuelle |
|---|---|---|
| [m1n1](audit/port.md) | Deux compilations du prototype T6040 donnent les mêmes images. Le prototype reconnaît les CPU et définit les paramètres SMP et UART. | Le banc prépare encore une partie de l’état normalement fourni par `hv_init`. |
| [Transfert vers Mu](audit/mu-start.md) | m1n1 charge les arguments depuis la mémoire, initialise le masque invité et publie deux pages de l’arbre matériel hôte. Leur lecture est vérifiée séparément en EL1. | Le banc fournit les paramètres T6040 du contrôleur d’interruptions et simule certains registres. |
| [Mémoire et exceptions EL2](audit/mu-sync.md) | Avec les [tables de second niveau](audit/mu-stage2.md) actives, `hv_exc_sync` et `hv_handle_dabort` exécutent la [reprise de la lecture ADT](audit/mu-retry.md). Le verrou est libéré avant ERET. | La réparation est limitée à une lecture. Le banc simule des registres EL2 et présente à Mu un identifiant Cortex-A57. |
| [Arrêt sur refus](audit/mu-stop.md) | Le CPU quitte le masque invité et les deux voies de retour restent bloquées. Une double panne ou une restauration incomplète entraîne la quarantaine. | Le banc active explicitement cette fonction. |
| [Restauration et reprise](audit/mu-stop.md#restauration-sous-verrou) | Après une erreur de pagination, m1n1 rétablit les entrées ADT et `boot_args` sous verrou. Le mode 2 autorise une seule nouvelle tentative. | Le défaut est injecté. Le test suppose des tables préparées et un seul CPU. |
| [Changement de page à chaud](audit/mu-remap.md) | Après invalidation du cache de traduction (TLB), Mu relit ses paramètres sur la nouvelle page. Sans invalidation, le témoin lit l’ancienne adresse vidéo. | La cohérence entre cœurs reste à vérifier. |
| [Mu et ACPI](audit/mu-boot.md) | Le profil recompilé réserve douze zones mémoire. La [sonde EFI](audit/efi-probe.md) vérifie les douze entrées CPU et la [console série](audit/mu-uart.md) accepte les commandes. | Les interruptions du minuteur sont injectées par le banc. Le firmware propre au T6040 reste à construire. |
| [Multicœur et interruptions](audit/interrupts.md) | Un [test QEMU séparé](audit/qemu.md) obtient douze réponses et détecte un cœur manquant, une erreur de routage et une inversion de priorité. | Les douze cœurs ne sont pas encore lancés ensemble sous Mu. Le contrôleur Apple AICv3 reste à intégrer. |

## Plan d’avancement

Les essais des versions 0.3 à 0.5 avancent en parallèle. Chaque jalon reste ouvert jusqu’à validation de son critère sur le profil visé.

| Version | État | Critère de passage |
|---|---|---|
| 0.1 | Réalisé | Environnement initial et archive historique séparée. |
| 0.2 | En cours | Finaliser l’audit et reproduire les compilations de référence avec les dépendances épinglées. |
| 0.3 | Partiel | Valider ensemble la topologie T6040, la mémoire et le routage des interruptions dans m1n1. |
| 0.4 | Partiel | Construire deux fois le firmware UEFI cible dans des environnements propres et comparer les images. |
| 0.5 | Partiel | Atteindre le shell du profil T6040 en simulation depuis l’initialisation de m1n1. |
| 0.6 | À faire | Démarrer WinPE ARM64 en simulation depuis un disque virtuel. |
| 0.7 | À faire | Démarrer Windows 11 Pro ARM64. |
| 0.8 | À faire | Intégrer les pilotes de stockage, d’entrée et de réseau. |
| 0.9 | À faire | Activer et tester l’accélération graphique. |
| 1.0 | À faire | Proposer un assistant graphique d’installation. |

## À déboguer

| Problème observé | Conséquence | Vérification attendue |
|---|---|---|
| [Initialisation du vGIC](audit/mu-start.md) | Le profil T6040 manque dans la sélection des puces. Sans redistributeur initialisé, le retour d’exception échoue. | Intégrer le profil dans les sources et relier le plan 42 bits de m1n1 au firmware Mu encore en 36 bits. |
| [Retour de hv_map_hw](audit/mu-start.md) | Le banc intercepte l’échec de publication de l’arbre hôte. La fonction `hv_start` ignore encore le code de retour. | Interrompre le transfert dans m1n1 avant `hv_enter_guest` si la publication échoue. |
| [Échec de la restauration](audit/mu-stop.md) | Si m1n1 ne peut pas rétablir la page initiale, les paramètres peuvent rester absents ou redirigés. L’invité reste arrêté. | Vérifier que tous les cœurs quittent l’invité avant toute réutilisation des pages. |
| [Dépendance Mu indisponible](audit/port.md) | Mu `4ffc4744` demande MU_BASECORE `636ae5d4`, introuvable lors du dernier contrôle. Les essais utilisent Mu `4ce521db`, antérieur à ANS-DIRECT. | Retrouver la révision exacte et reproduire la compilation ANS-DIRECT séparément du témoin J313. |
| [Indexation des CPU](audit/topology.md) | Les identifiants matériels passent de 7 à 10. L’indexation directe produit quatre erreurs sur douze. Une affinité inconnue peut être confondue avec le cœur 0. | Intégrer la conversion testée, contrôler les identifiants MPIDR réels et vérifier le routage dans les deux sens. |
| [Journal des traductions](audit/mu-stage2.md) | Le champ `pa` conserve les bits d’attributs `0x7fc`. La traduction exécutée par le processeur émulé est correcte. | Vérifier les lecteurs du journal pour qu’ils distinguent l’adresse physique des attributs. |

## Prochaines étapes techniques

1. **Réduire les adaptations du banc.** Intégrer les paramètres du vGIC dans le profil compilé, vérifier le retour de `hv_map_hw` dans m1n1 et remonter vers `hv_init`.
2. **Étendre le test mémoire.** Vérifier sur plusieurs cœurs les invalidations du TLB, la libération du verrou et la quarantaine en cas d’échec.
3. **Automatiser les interruptions.** Brancher le minuteur émulé sur le contrôleur virtuel, tester la reprise de la console après une commande invalide et vérifier le routage multicœur.
4. **Préparer le profil T6040.** Vérifier les réservations mémoire et les tables ACPI, puis reproduire la construction du firmware. Commencer les essais de stockage sur disque virtuel avant de poursuivre les travaux [PCIe](audit/pcie.md) et [DART/SART](audit/iommu.md).

## Reproduire les contrôles

Depuis la racine du dépôt, lancer les neuf tests locaux hors ligne sur l’hôte de développement.

```sh
sh scripts/test.sh
```

La [dernière suite complète](TESTS.md#start-el2) compte **181 tests unitaires ou d’intégration, 7 scénarios QEMU et 12 démarrages de Mu**. Pour la reproduire, préparer les images avec [BUILD.md](BUILD.md), puis suivre la [procédure du profil compilé](TESTS.md#stop-el2) avec `OB_MU_RETRY=1` et `OB_MU_STOP`. Les chemins de compilation sont propres au banc. Les images et journaux de VM sont exclus de Git.

## Références et suivi

- [Matériel](HARDWARE.md) · [Vérifications locales](audit/local.md) · [Windows et dépendances](audit/windows.md) · [Lignées de m1n1](audit/m1n1.md) · [Firmware et pilotes NT](audit/nt.md) · [Autres projets](audit/others.md) · [Licences](LICENSES.md)
- Les sources du projet se trouvent dans [port](port/) et [scripts](scripts/). Les [analyses](audit/) précisent les révisions, les conditions d’essai et leurs limites.
- `develop` rassemble les étapes testées. `main` conserve les jalons validés avec Laury. Les [consignes du projet](AGENTS.md) encadrent les fusions et les essais matériels.
