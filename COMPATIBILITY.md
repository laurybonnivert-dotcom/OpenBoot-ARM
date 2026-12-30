# Matrice de compatibilité

Mise à jour après clonage : voir audit/local.md pour les vérifications locales qui remplacent les constats Web initiaux.

| Fonction | M1 T8103, J313, sources paulsmir | M4 Pro T6040, J614sAP | Validation à obtenir |
|---|---|---|---|
| CPU | Profil invité fixé à 8 | 12 physiques relevés | Valider le chemin m1n1 après les [essais PSCI en VM](audit/qemu.md) |
| Mémoire | Layout J313 aligné à 16 Kio | 24 Gio physiques, [traduction de second niveau](audit/mu-stage2.md) et [reprise d’une lecture ADT](audit/mu-retry.md) testées sur le plan J313 en émulation | Déduire les réservations EL2 et UEFI du matériel avant allocation |
| Interruptions | GICv3 virtuel | AICv3 relevé dans macOS. [Mu GICv3, SGI et priorités](audit/gicv3-sgi.md) testés en émulation | Étudier le [routage AICv3](audit/interrupts.md) et les temporisateurs |
| Firmware | Mu 4ce521db lancé dans Unicorn | [Profil recompilé](audit/mu-boot.md) à douze entrées et douze réservations en émulation, [passage EL2 → EL1h](audit/mu-handoff.md) réussi sur un seul cœur, paquet T604X absent | Définir les paramètres matériels T6040 et tester le démarrage |
| Stockage | Pont NVMe autonome, AppleAns annoncé | ANS relié à [SART v3](audit/iommu.md), profil direct limité au T8103 | Commencer par un disque simulé |
| Écran | GPU annoncé en mode assisté | Framebuffer initial Linux, GPU à faire | Valider stride et format avant toute accélération |
| Entrées et réseau | Clavier, pavé et Wi-Fi documentés | Clavier et Wi-Fi Linux, pavé à préciser | Vérifier les identifiants et pilotes Windows |
| USB | Pas de transposition établie | USB2/3 des ports TB encore TBA chez Asahi | Éviter de dépendre d’un disque USB au premier test |
| Windows | Autonome partiel rapporté | Aucun démarrage démontré ici | [Windows PE ARM64 en émulation](TESTS.md#winpe-quad-usb). Trois réponses USB à quatre CPU et six réponses guidées à deux CPU. Aucun démarrage physique |

Sources : [audit J313](audit/windows.md), [Asahi M4](https://asahilinux.org/docs/platform/feature-support/m4/) et [noyau Asahi, branche asahi](https://github.com/AsahiLinux/linux/tree/asahi). Les indications linux-asahi signalent des travaux Linux, sans garantie de disponibilité dans une distribution ni de pilote NT. L’installateur Asahi est indiqué indisponible pour ce modèle. Examiner les DTS Apple, les pilotes irqchip, PCIe et NVMe à révision fixe avant de retenir des paramètres. Aucun arbre Linux local audité.

## Actualisation du 22 décembre

Identification des cœurs T6040, sélection SMP et constante UART compilées dans le prototype isolé. PCIe et ACPI spécifiques au M4 Pro non intégrés. Les contrôles J313 portent sur un invité à huit vCPU. Voir [audit/port.md](audit/port.md).

## Contrôles sur données J614sAP

Les [tables à douze vCPU](audit/topology.md) et le [modèle de descripteurs PCIe](audit/pcie.md) sont des composants de laboratoire testés séparément. Ni le routage réel des interruptions ni un transfert PCIe n’ont été validés. Le firmware J313 de référence conserve huit vCPU.
