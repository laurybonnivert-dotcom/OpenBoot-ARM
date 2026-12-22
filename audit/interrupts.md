# Interruptions sur J614sAP

## Résultat principal

La lecture de la propriété compatible du nœud aic donne aic,3. Dans le fork paulsmir 57541fa9, aic_init sélectionne aic3 pour cette valeur. Le chemin de GICD_IROUTER dans hv_vgic.c appelle smp_get_id puis aic_set_affinity quand une route existe. Dans aic.c, cette dernière fonction quitte immédiatement pour toute version différente de 1. Le routage vers le cœur demandé reste donc à établir sur M4 Pro.

Le banc exécute la fonction du binaire T6040 avec une structure AIC factice. La zone cible se trouve dans la RAM Unicorn. Une sonde surveille toutes ses écritures. Pour l’IRQ fictive 601 et le CPU 13, une écriture du masque 0x2000 apparaît sur le profil v1. Aucune écriture n’apparaît sur v2 ou v3. Ce test ne détermine ni le routage par défaut du contrôleur réel, ni la possibilité de relayer une interruption en logiciel.

## Contrat invité

Le calcul de port/irouter.c accepte les écritures entières alignées de huit octets de 0x6100 à 0x7fd8. Il sépare l’INTID, l’UID de la MADT et le cpu-id hôte. Les accès partiels, les champs réservés et le mode de sélection automatique IRM sont hors du modèle. Toute erreur efface le résultat. Un cœur inconnu ou hors ligne ne doit jamais provoquer de repli implicite sur le CPU 0.

Deux fonctions du binaire enregistrent puis relisent une route fictive 601 vers 89. Elles refusent les doublons et le numéro virtuel réservé 64. La route statique 857 provient du J313 et ne fournit aucune correspondance pour le M4 Pro.

## SGI en attente

Le banc applique le masque de cibles de port/sgi.c à un tableau synthétique de bits en attente par CPU. Il appelle ensuite la fonction hv_sgi_ack_and_take_pending du binaire avec un acquittement simulé. Les envois répétés du même numéro fusionnent. Un bit ajouté pendant le rappel est récupéré par l’échange atomique. Le test vérifie l’ordre des opérations sur un seul fil. L’envoi physique, les registres de liste du GIC, les priorités et les courses réelles restent à vérifier.
