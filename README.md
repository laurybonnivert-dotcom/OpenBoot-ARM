# OpenBoot ARM · v0.2 en cours

Mise à jour après clonage : voir audit/local.md pour les vérifications locales qui remplacent les constats Web initiaux.

Recherche sur le démarrage de Windows 11 Pro ARM64 indépendamment de macOS sur Mac16,8. Hypothèse de travail : initialisation Apple par m1n1, couche EL2 présentant un GIC virtuel, firmware Mu et tables ACPI adaptées, puis Windows PE. Aucun installeur disponible.

Lire [STATUS](STATUS.md), [COMPATIBILITY](COMPATIBILITY.md) et [BUILD](BUILD.md). Lancer `sh scripts/test.sh` pour reproduire les contrôles locaux sans réseau. Les sources originales sont dans port et scripts. Les analyses de tiers sont dans audit.

- [Windows et dépendances](audit/windows.md)
- [Trois lignées de m1n1](audit/m1n1.md)
- [Firmware et pilotes NT](audit/nt.md)
- [Autres projets](audit/others.md)
- [Matériel](HARDWARE.md), [tests](TESTS.md), [licences](LICENSES.md), [suite](TODO.md), [jalons](ROADMAP.md), [journal](CHANGELOG.md), [consignes](AGENTS.md)

## Branches et intégration

`main` conserve les jalons validés avec Laury. [develop](https://github.com/laurybonnivert-dotcom/OpenBoot-ARM/tree/develop) rassemble les étapes testées. Chaque tâche évolue dans sa propre branche jusqu’à sa validation technique. Le détail du processus figure dans [AGENTS.md](AGENTS.md).

## Banc de test ARM64

La [procédure complète](BUILD.md) exécute 109 contrôles avec les deux images Mu et QEMU. Le [rapport de topologie](audit/topology.md) détaille les erreurs d’indexation reproduites sur le profil J614sAP et la sélection des cibles d’interruptions logicielles.

La [sonde UEFI ARM64](audit/efi-probe.md) vérifie que le profil ACPI à douze cœurs est lisible depuis une table système synthétique. Le volume de diagnostic est non amorçable.

[Premier démarrage EDK2 générique](audit/qemu.md) sur une VM ARM64. Trois essais supplémentaires vérifient la publication et le retrait des tables de test, y compris après interruption. Le démarrage de Mu pour T6040 reste à démontrer.

Quatre scénarios PSCI complètent les trois démarrages UEFI. Ils vérifient la livraison par vecteur IRQ entre vCPU, la détection d’un cœur manquant, d’un mauvais routage et d’une inversion de priorité. Voir la [comparaison avec les projets existants](audit/interrupts.md).

## Premier shell Mu en émulation

Le [banc Mu](audit/mu-boot.md) compare le témoin J313, sa variante ACPI et le profil recompilé sur un CPU émulé. Seul le profil recompilé réserve les douze zones de mémoire du modèle. Le shell charge une application EFI depuis un disque virtuel. Voir [la procédure](BUILD.md). Aucun changement du démarrage du Mac.
