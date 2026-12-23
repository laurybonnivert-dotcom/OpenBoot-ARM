# OpenBoot ARM

Démarrer **Windows 11 Pro ARM64** indépendamment de macOS sur un **MacBook Pro M4 Pro** (Mac16,8, J614sAP, T6040, 12 cœurs, 24 Gio).

> **État au 23 décembre 2026 · v0.2 en cours**
>
> En émulation, m1n1 lance Mu et le shell UEFI répond. Le démarrage physique du M4 Pro, WinPE et Windows restent à démontrer. Aucun installeur n’est disponible.

[**Suivre les dernières avancées sur develop**](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/README.md) · [Résultats des tests](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/TESTS.md) · [Travail restant](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/TODO.md) · [Journal](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/CHANGELOG.md)

Cette page résume les jalons validés. Le code et les essais en cours sont sur [`develop`](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/tree/develop). Les résultats ci-dessous concernent cette branche de développement. La branche `main` conserve le code du dernier jalon approuvé.

## Résultats obtenus en laboratoire

| Essai | Résultat observé |
|---|---|
| [Démarrage UEFI](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/audit/mu-init.md) | Depuis `hv_init`, m1n1 prépare l’invité et transfère l’exécution à Mu. La sonde ACPI se termine et le shell reprend. |
| [Mémoire](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/audit/mu-stop.md) | Sur la faute injectée, m1n1 restaure la page et Mu réexécute la lecture. En cas d’échec de la restauration, l’invité reste arrêté. |
| [Démarrage multicœur](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/audit/mu-active.md) | Les 11 cœurs secondaires émulés entrent en parallèle dans l’invité pendant que le cœur principal continue de travailler. |
| [Charge sur 12 cœurs](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/audit/mu-halt.md) | Les 12 compteurs ont progressé pendant 180,39 secondes. Les résultats des calculs sont exacts et le shell reprend. |
| [Appels PSCI et interruptions](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/audit/psci-parallel.md) | Dix appels simultanés ont reçu les réponses attendues. Après la quarantaine, le CPU 11 a reçu une interruption tardive et rejoint l’attente sans reprendre l’invité. |

Le [bilan du 23 décembre](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/f489cd6af84d54546dbe96d165e8588730071fa8/TESTS.md#psci-parallel) recense **81 contrôles ciblés réussis, dont 17 nouveaux**. Les répétitions ne sont pas cumulées. Le banc utilise une variante de Mu dérivée du M1 J313 et simule encore une partie de la plateforme.

## Plan d’avancement

| Version | État | Critère pour franchir le jalon |
|---|---|---|
| 0.1 | Terminé | Environnement initial et archive historique séparée. |
| 0.2 | En cours | Finaliser l’audit et reproduire les compilations de référence avec les dépendances épinglées. |
| 0.3 | Partiel | Valider ensemble les 12 cœurs, la mémoire et le routage des interruptions du T6040. |
| 0.4 | Partiel | Produire deux images identiques du firmware UEFI cible dans deux environnements propres. |
| 0.5 | Partiel | Atteindre le shell UEFI en simulation avec le firmware propre au M4 Pro depuis l’initialisation de m1n1. |
| 0.6 | À faire | Démarrer WinPE ARM64 en simulation sur un disque virtuel. |
| 0.7 | À faire | Démarrer Windows 11 Pro ARM64 et vérifier la stabilité du noyau. |
| 0.8 | À faire | Valider le stockage, les périphériques d’entrée et le réseau. |
| 0.9 | À faire | Activer et tester l’accélération graphique. |
| 1.0 | À faire | Proposer un assistant graphique d’installation et de restauration. |

## Points prioritaires du jalon

1. **Blocages multicœurs.** Tester les commandes déjà engagées à l’expiration du délai et le retour désordonné de plusieurs cœurs. Garder les pages des absents réservées.
2. **Interruptions.** Aligner les adresses du contrôleur virtuel et de Mu, puis suivre une interruption du minuteur jusqu’à l’invité. Le routage sur l’AICv3 physique reste à valider.
3. **Mémoire.** Vérifier que les 12 cœurs cessent d’utiliser les anciennes traductions avant de réaffecter une page.
4. **Firmware M4 Pro.** Résoudre la dépendance manquante de Mu, vérifier les réservations mémoire et les tables ACPI, puis reproduire la construction du profil T6040.

Les [étapes détaillées](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/ROADMAP.md) évoluent avec les essais. Tout démarrage physique nécessite une autorisation distincte.

## Repères du dépôt

- [Construire les profils de laboratoire sur develop](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/BUILD.md) · [Compatibilité](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/blob/develop/COMPATIBILITY.md)
- [Matériel](HARDWARE.md) · [Licences](LICENSES.md) · [Consignes de contribution](AGENTS.md)
- [Windows et dépendances](audit/windows.md) · [Trois lignées de m1n1](audit/m1n1.md) · [Firmware et pilotes NT](audit/nt.md) · [Autres projets](audit/others.md)
