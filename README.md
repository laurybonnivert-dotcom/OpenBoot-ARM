# OpenBoot ARM

OpenBoot ARM vise à démarrer Windows 11 Pro ARM64 indépendamment de macOS sur un **MacBook Pro M4 Pro** (Mac16,8, profil J614sAP, puce T6040, 12 cœurs, 24 Gio).

**22 décembre 2026 · [develop](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/tree/develop) · v0.2 en cours · 156 contrôles réussis**

Le prototype atteint le **shell UEFI en émulation**. Après une faute mémoire provoquée pendant le démarrage de Mu, un gestionnaire expérimental de l’hyperviseur restaure la page manquante. Le gestionnaire redirige aussi une page de paramètres déjà utilisée. Mu reprend la lecture, lance la sonde ACPI sur commande série et revient au shell.

Le banc utilise un firmware de laboratoire dérivé du M1 J313 sur **un seul cœur émulé**. Le démarrage physique sur M4 Pro, WinPE et Windows restent à démontrer. Aucun installeur n’est disponible.

[État détaillé](STATUS.md) · [Plan par version](ROADMAP.md) · [Tâches ouvertes](TODO.md) · [Compatibilité](COMPATIBILITY.md) · [Tests](TESTS.md) · [Journal](CHANGELOG.md)

## État actuel

| Composant | Résultat observé | Limite actuelle |
|---|---|---|
| [m1n1](audit/port.md) | Deux compilations du prototype T6040 donnent les mêmes images. Le prototype reconnaît les CPU et définit les paramètres SMP et UART. | Le banc commence à la [fin de hv_start](audit/mu-handoff.md). L’initialisation complète reste à exécuter. |
| [Mémoire et exceptions EL2](audit/mu-retry.md) | Les [tables de second niveau](audit/mu-stage2.md) sont actives. Après restauration d’une page de 16 Kio de l’arbre matériel Apple (ADT), ERET relance la même instruction avec son contexte intact. | Une seule lecture connue est récupérable. Le banc adapte Unicorn et deux instructions de la copie RAM de m1n1. Une écriture, un refus de permission ou une seconde faute arrêtent le test. |
| [Changement de page à chaud](audit/mu-remap.md) | Après invalidation du cache de traduction (TLB), Mu relit ses paramètres sur la nouvelle page. Sans invalidation, le témoin lit l’ancienne adresse vidéo. | Une seule transition sur un cœur émulé. La cohérence entre cœurs reste à vérifier. |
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
| [Reprise dans m1n1](audit/mu-remap.md#point-dintégration-à-déboguer) | À la lecture du code, le gestionnaire amont refuse la page absente du test. Il prévoit une reprise pour une page déjà mappée. | Tester les deux cas dans le gestionnaire complet et vérifier qu’un défaut de permission persistant ne boucle pas. |
| [Dépendance Mu indisponible](audit/port.md) | Mu `4ffc4744` demande MU_BASECORE `636ae5d4`, introuvable lors du dernier contrôle. Les essais utilisent Mu `4ce521db`, antérieur à ANS-DIRECT. | Retrouver la révision exacte et reproduire la compilation ANS-DIRECT séparément du témoin J313. |
| [Indexation des CPU](audit/topology.md) | Les identifiants matériels passent de 7 à 10. L’indexation directe produit quatre erreurs sur douze. Une affinité inconnue peut être confondue avec le cœur 0. | Intégrer la conversion testée, contrôler les identifiants MPIDR réels et vérifier le routage dans les deux sens. |
| [Journal des traductions](audit/mu-stage2.md) | Le champ `pa` conserve les bits d’attributs `0x7fc`. La traduction exécutée par le processeur émulé est correcte. | Vérifier les lecteurs du journal pour qu’ils distinguent l’adresse physique des attributs. |

## Prochaines étapes techniques

1. **Intégrer le gestionnaire de m1n1.** Rejouer le scénario avec `hv_exc_sync`, contrôler les refus et avancer le point de départ du banc jusqu’à l’initialisation de l’hyperviseur.
2. **Étendre le test mémoire.** Provoquer une erreur entre le retrait et la publication de la page, vérifier le retour à un état connu, puis tester la cohérence entre cœurs.
3. **Automatiser les interruptions.** Brancher le minuteur émulé sur le contrôleur virtuel, tester la reprise de la console après une commande invalide et vérifier le routage multicœur.
4. **Préparer le profil T6040.** Vérifier les réservations mémoire et les tables ACPI, puis reproduire la construction du firmware. Commencer les essais de stockage sur disque virtuel avant de poursuivre les travaux [PCIe](audit/pcie.md) et [DART/SART](audit/iommu.md).

## Reproduire les contrôles

Depuis la racine du dépôt, lancer les neuf tests locaux hors ligne sur l’hôte de développement.

```sh
sh scripts/test.sh
```

La [dernière suite complète](TESTS.md#remap-el2) compte **141 tests unitaires ou d’intégration, 7 scénarios QEMU et 8 démarrages de Mu**. Pour la reproduire, préparer les images avec [BUILD.md](BUILD.md), puis suivre la [procédure EL2](TESTS.md#reprise-el2) avec `OB_MU_RETRY=1`. Les chemins de compilation sont propres au banc. Les images et journaux de VM sont exclus de Git.

## Références et suivi

- [Matériel](HARDWARE.md) · [Vérifications locales](audit/local.md) · [Windows et dépendances](audit/windows.md) · [Lignées de m1n1](audit/m1n1.md) · [Firmware et pilotes NT](audit/nt.md) · [Autres projets](audit/others.md) · [Licences](LICENSES.md)
- Les sources du projet se trouvent dans [port](port/) et [scripts](scripts/). Les [analyses](audit/) précisent les révisions, les conditions d’essai et leurs limites.
- `develop` rassemble les étapes testées. `main` conserve les jalons validés avec Laury. Les [consignes du projet](AGENTS.md) encadrent les fusions et les essais matériels.
