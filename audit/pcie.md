# PCIe J614sAP · vérification des descripteurs

Le nœud apcie0 lu depuis macOS porte la compatibilité apcie,t6040 et déclare quatre ports. Le relevé de tests/j614s-apcie0.json garde les tailles des 35 entrées de reg et les indices de ponts observés. Il ne contient pas les adresses. Deux noms de pont distincts sont visibles, pci-bridge0 et pci-bridge1. Cela ne démontre ni l’absence physique des deux autres ports ni l’état de leurs liens.

## Écarts entre les forks

Le fork paulsmir 57541fa9 cherche /arm-io/apcie et les deux variantes GE. Il ne contient pas la branche apcie,t6040. Dans NT 6dcca476, ba6835d introduit le profil T8122, 9db6940 ajoute notamment le chemin apcie0 et 0f221fc sélectionne regs_t8132 pour T6040. Le changement 5e9a689 concerne T6030 et n’est pas à recopier en bloc. Le code Asahi 1c6e5d89 confirme la sélection et les décalages du profil T8132.

| Élément | Sélection de laboratoire |
|---|---|
| Entrées communes | 7 |
| Entrées par port | (35 − 7) / 4 = 7 |
| PHY commun et PHY | reg[2] avec décalages respectifs 0x4000 et 0x8000 |
| Masque de reset décrit par les sources | bit 4 pour T6040, contre bit 7 pour T8103 |
| Port 0, base / LTSSM / PHY / INTR2AXI | 7 / 8 / 9 / 11 |
| Port 1, base / LTSSM / PHY / INTR2AXI | 14 / 15 / 16 / 18 |

Le module port/pcie_layout.c calcule uniquement des indices, décalages et un masque à partir de métadonnées. Il ne mappe aucun registre, ne commande ni alimentation ni reset et ne configure ni DMA ni DART. Il reste séparé du pilote. Avant intégration, confronter le relevé macOS à l’ADT de démarrage et vérifier le comportement si la liste des ponts diffère.
