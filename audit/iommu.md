# Relations PCIe, DART et stockage du J614sAP

La sonde interroge uniquement les nœuds utiles de l’arbre macOS. Elle compare en mémoire les références iommu-parent des périphériques avec les AAPL,phandle des nœuds de traduction. Elle vérifie séparément leur place sous le contrôleur et le pont PCIe. Les références temporaires et les adresses de registres sont exclues du fichier de test.

| Périphérique | Pont d’apcie0 | Nœud de traduction | Parent | reg du nœud de traduction |
|---|---|---|---|---|
| Wi-Fi | 0 | mapper-apcie0-wlan | dart-apcie0 | 1 |
| Bluetooth | 0 | mapper-apcie0-bt | dart-apcie0 | 2 |
| Lecteur SD | 1 | mapper-apcie1 | dart-apcie1 | 1 |

La valeur reg n’est pas assimilée à un identifiant de flux matériel. Les deux DART annoncent dart,t8110. Le parent d’interruptions déclaré par les deux DART, apcie0 et ans est le nœud aic,3. L’ANS du stockage interne indique pour iommu-parent le nœud sart-ans, compatible sart,coastguard, version 3. Ce chemin est distinct des deux DART PCIe relevés.

## Conséquences pour le fork 57541fa9

- dart.c reconnaît dart,t8110. Le chemin optionnel Wi-Fi de hv_apcie_dma.c suppose cependant des registres T8020 et le profil PCIe T81XX. Aucun transfert DMA ne doit être déduit de cette reconnaissance.
- sart.c reconnaît la version 3. Le chemin d’intégration de hv_ans_platform.c rejette explicitement les puces autres que T8103. Conserver cette condition et travailler sur un disque simulé.
- Les associations relevées sur macOS restent à comparer à l’ADT de démarrage. Aucun pilote, transfert, changement de traduction ou accès au contenu du stockage n’a été essayé.
