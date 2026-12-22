# Premier démarrage UEFI ARM64 générique en VM · 22 décembre 2026

Le firmware EDK2 fourni par QEMU a démarré sur la machine virtuelle virt et a lancé l’application ARM64 du projet depuis un volume FAT16 virtuel en lecture seule. La console identifie le firmware edk2-stable202608-prebuilt.qemu.org. Cette étape valide le chemin de chargement EFI et la publication ACPI dans ce firmware générique. Le firmware Apple Mu, m1n1 et Windows restent hors de ce démarrage.

## Essais réalisés

| VM | Résultat observé |
|---|---|
| 12 vCPU, trois clusters de quatre, GICv3 | Douze entrées GICC actives lues dans la MADT de QEMU. Trois tables de test publiées, relues et retirées. |
| 2 vCPU, interruption volontaire | Arrêt de la publication après la deuxième table. Retrait des deux tables en ordre inverse et vérification de l’état initial. |
| 2 vCPU, marque absente | Refus avant tout appel d’installation. Une nouvelle tentative du gestionnaire de démarrage est admise uniquement si elle se termine aussi par un refus. |

L’application exige la marque OBTEST dans le champ OEM de la FADT. Elle enregistre les adresses et CRC32 des tables initiales de la XSDT, puis utilise EFI_ACPI_TABLE_PROTOCOL. Après chaque opération, elle retrouve le RSDP et la XSDT, vérifie les sommes de contrôle, le nombre de tables, les références et CRC initiaux, puis compare les copies installées octet par octet. La restauration concerne les entrées de la XSDT et les tables référencées. Le firmware peut déplacer le RSDP ou la XSDT.

Le banc vérifie d’abord les empreintes des trois fichiers AML compilés. Pour éviter des définitions matérielles concurrentes, il remplace leurs signatures par OEM0, OEM1 et OEM2 et recalcule les sommes de contrôle. Les données de la MADT, de la PPTT et de la GTDT sont ainsi transportées sans remplacer les descriptions actives de la VM. Ce test ne prouve pas qu’un système d’exploitation puisse les utiliser pour démarrer.

## Écart de topologie

| UID | MPIDR dans la MADT de QEMU | MPIDR du modèle J614sAP |
|---|---|---|
| 0 à 3 | 0 à 3 | 0 à 3 |
| 4 à 7 | 4 à 7 | 0x10100 à 0x10103 |
| 8 à 11 | 8 à 11 | 0x10200 à 0x10203 |

La comparaison exécutée dans la VM confirme les huit écarts. La fonction virt_cpu_mp_affinity de QEMU 11.2.0 regroupe jusqu’à 16 cœurs par champ Aff0 avec GICv3. Le paramètre de trois clusters ne suffit donc pas à reproduire le modèle M4 Pro. Ces données ne mesurent pas les MPIDR physiques et ne prouvent pas que les douze cœurs ont exécuté du code invité.

## Limites et isolation

Le journal EDK2 signale des échecs de démarrage de certaines images, une initialisation ArmTrngLib incomplète et un TPM absent. La sonde démarre malgré ces messages. Leurs conséquences pour Windows restent à étudier. Aucun TPM ni démarrage sécurisé n’a été validé.

QEMU utilise TCG, 512 Mio de mémoire, aucun réseau et aucun partage de dossier. Le code EDK2 et le disque FAT sont en lecture seule. Chaque scénario repart d’une copie temporaire des variables UEFI sur le SSD externe. Le programme hôte arrête sa propre VM après le marqueur final ou après 90 secondes. Aucune opération ne cible le firmware, les partitions ou les paramètres de démarrage du Mac. L’instance Lima existante est restée intacte.

## Conversion des affinités par UID

Le module port/affinity.c indexe les deux MADT par UID ACPI, indépendamment de la position de leurs entrées GICC. Les deux domaines restent explicites. Le profil de laboratoire impose les affinités J614sAP synthétiques. Le domaine VM accepte des affinités uniques sur les quatre champs, puis le scénario QEMU vérifie le profil attendu propre à virt.

Dans la VM à douze cœurs, le programme traduit chaque affinité de QEMU vers le modèle puis en sens inverse. Il calcule ensuite la cible de l’INTID 32 et contrôle la conversion du cpu-id obtenu en UID invité. Après installation, il utilise la copie OEM0 relue dans la XSDT. Le contrôle est répété après chaque modification de la liste de tables. Le marqueur TRANSLATED est émis après les douze allers-retours initiaux. Aucune interruption physique ou virtuelle n’est envoyée par ce test.

Une initialisation échouée invalide la correspondance précédente. Les entrées absentes, désactivées, dupliquées, mal dimensionnées ou incompatibles sont refusées. La valeur de sortie en cas d’échec est UINT64_MAX afin de distinguer l’erreur du cœur zéro.

## Services UEFI exposés à l’application

Les deux scénarios marqués exécutent trois sondes avant la publication ACPI. Le scénario témoin sans marque ne lance aucune sonde.

| Service | Mesure sur le firmware testé | Limite |
|---|---|---|
| EFI_RNG_PROTOCOL | GetRNG réussit pour 32 octets dans les deux VM, avec virtio-rng sur celle à douze vCPU et sans ce périphérique sur celle à deux vCPU | L’avertissement ArmTrngLib persiste. Le test ne détermine ni la source retenue ni la qualité de l’aléa. Les octets sont effacés sans journalisation. |
| EFI_TCG2_PROTOCOL | LocateProtocol retourne EFI_NOT_FOUND | La configuration locale de QEMU indique TPM support NO. Aucun TPM virtuel n’est exercé. |
| EFI_MP_SERVICES_PROTOCOL | LocateProtocol retourne EFI_NOT_FOUND | Le démarrage des processeurs secondaires est testé indépendamment avec PSCI. |

Les assertions portent sur cette combinaison précise de versions et de périphériques. Un changement de profil déclenche une nouvelle vérification. Le succès de la suite n’établit pas la compatibilité Windows.

## Exécution multicœur dans une VM distincte

Le programme ELF ARM64 est chargé directement dans la RAM de QEMU virt avec 128 Mio de mémoire, sans disque, réseau, UEFI, m1n1 ni système invité. Il s’exécute au niveau EL1 sur le contrôleur PSCI simulé par QEMU TCG avec le conduit HVC. Les adresses de l’ELF et du port série sont propres à cette machine virtuelle. Ce programme ne doit jamais être chargé sur le Mac physique.

Le premier CPU contrôle avec AFFINITY_INFO que chaque CPU secondaire est éteint avant CPU_ON. Chaque vCPU lit son MPIDR_EL1 virtuel, en extrait les affinités et publie dans un emplacement individuel le résultat, l’affinité de laboratoire et le cpu-id attendu. Les écritures et les lectures du drapeau de disponibilité utilisent les ordres release et acquire. Le CPU initial vérifie l’état en ligne et produit douze lignes. Le contrôleur Python compare chaque champ aux UID de QEMU, à la MADT compilée et au relevé J614sAP. Le programme teste la correspondance des identifiants, sans envoyer d’interruption entre cœurs.

Dans le témoin à onze vCPU, la demande d’état pour l’UID 11 reçoit le code PSCI de paramètre invalide. Le seul résultat accepté est MISSING_LAST. Les deux scénarios ont été répétés trois fois avant la suite complète. Un premier essai s’était interrompu lors du formatage du premier enregistrement. Le désassemblage montrait une écriture non alignée. La compilation avec -mstrict-align a permis de terminer les deux scénarios.

Les réponses des douze vCPU confirment l’exécution dans cette VM. Les MPIDR et le démarrage des cœurs du M4 Pro physique restent à valider.

## Livraison SGI dans QEMU virt · 22 décembre 2026

Après CPU_ON, chaque vCPU initialise son redistribueur de la VM et l’interface système GICv3. Le vCPU 0 traduit les requêtes synthétiques avec port/sgi.c, puis écrit ICC_SGI1R_EL1 avec le masque des UID QEMU ou le bit de diffusion. Les douze vCPU interrogent ICC_IAR1_EL1 au même tour. Les destinataires vérifient l’INTID 3, son état actif, sa désactivation après ICC_EOIR1_EL1 et l’absence de second envoi. Les autres doivent lire 1023. Le tour suivant attend les douze résultats. Durant ces cinq tours, les exceptions IRQ restent masquées et la réception est vérifiée par interrogation.

| Tour | UID attendus | Masque invité | Masque cpu-id théorique | Masque reçu |
|---|---|---|---|---|
| 1 | 1 et 3 | 000a | 000a | 000a |
| 2 | 4 et 6 | 0050 | 0050 | 0050 |
| 3 et 4 | 8 et 11, puis répétition après EOI | 0900 | 2400 | 0900 |
| 5 | 1 à 11, diffusion hors émetteur | 0ffe | 3cfe | 0ffe |

Le lanceur Python calcule les masques de référence avec les UID attendus et les cpu-id relevés. Un second ELF injecte volontairement 2400 au tour 3. Seul l’UID 10 reçoit le signal, le bit 13 correspond à un vCPU absent. Le lanceur exige le diagnostic exact `SMP SGI_MISMATCH 0900 0400` après les deux tours réussis. Une expiration ou un arrêt prématuré échoue.

Les adresses viennent de hw/arm/virt.c de QEMU 11.2.0. Les contrôleurs et les affinités plates de virt sont simulés. Ces cinq tours ne mesurent ni latence, ni réveil physique, ni chemin EL2 de m1n1.

## Exceptions IRQ sur le GICv3 de virt · 22 décembre 2026

Trois tours suivent les cinq tours par interrogation. Chaque processeur dispose de sa pile. VBAR_EL1 désigne une table alignée sur 2 Kio. Le vecteur IRQ à SPx se trouve à +0x280, conformément au [modèle d’exceptions Arm](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/Learn%20the%20Architecture/Exception%20model.pdf). Le désassemblage de l’ELF nominal montre la branche depuis 0x40200a80 vers irq_entry à 0x40201000. Le gestionnaire sauvegarde les registres volatils et revient par ERET. Les autres vecteurs arrêtent le cœur et entraînent un échec au délai maximal.

| Émetteur QEMU | cpu-id du modèle | Requête | Résultat requis |
|---|---|---|---|
| 8 | 10 | Liste vide | Aucun appel du gestionnaire |
| 8 | 10 | SGI 3 en diffusion | Les 11 autres vCPU entrent chacun une fois, masque invité 0x0eff et masque hôte théorique 0x38ff |
| 11 | 13 | SGI 3 puis 4 vers les UID 0 et 2 | Les deux destinataires observent 4, 4, 3. Tous les autres restent silencieux |

L’émetteur secondaire publie la fin des envois avant le démasquage des IRQ. Les deux SGI sont donc disponibles pour arbitrage. L’INTID 4 a la priorité 0x20, l’INTID 3 la priorité 0x80. Le gestionnaire compare ICC_RPR_EL1 à la valeur programmée et vérifie l’état actif. Au premier traitement de 4, le destinataire se renvoie 4 avant la fin de l’interruption. L’état actif et en attente doit être visible. Une seconde lecture IAR pendant le traitement doit retourner 1023, puis la fin d’interruption doit libérer l’état actif. La seconde livraison de 4 précède 3.

Le troisième ELF compile OB_IRQ_REVERSE_PRIORITY pour donner à 4 la priorité 0xc0. Le lanceur exige le diagnostic exact `SMP IRQ_ORDER 0443 0344` après la séquence 3, 4, 4. Une simple absence de réponse ne valide aucun témoin. Les IRQ imbriquées restent masquées pendant le gestionnaire. L’essai couvre l’arbitrage de requêtes déjà en attente et la réactivation après EOI. La préemption par un événement plus prioritaire en cours de traitement reste à mesurer.

Les groupes de quatre cœurs sont ceux du modèle J614sAP. Le GIC émulé utilise les UID plats de QEMU. Les chargements d’ELF et les écritures de registres concernent uniquement la RAM et les contrôleurs de la VM.
