# Première adaptation T6040 · 22 décembre 2026

## Référence J313

Le script amont scripts/build-standalone.sh de c507c8d, lignes 378–405, distingue trois compilations RELEASE=1. Les deux premières utilisent respectivement M1N1_STAGE0 et M1N1_STAGE1. La troisième fournit le Mach-O assisté. Les fonctions hv_stage_role_current des objets compilés renvoient respectivement 1, 2 et 0 d’après leur désassemblage. Il s’agit du profil release, sans les options de la branche expérimentale standalone/standing-port. Apple Clang 21 diffère du Clang 22.1.8 amont. Le paquet boot.bin, la suite complète amont et le firmware restent à produire ou tester.

## Prototype J614sAP

Sur une extraction du commit 57541fa9, le correctif MIT reprend les huit lignes fonctionnelles du commit NT e7061018d0b65523f45d36e0f0a7e47efd9279da de Florian Klink avec contexte adapté, sans réaligner les autres définitions. Valeurs MIDR 0x54 et 0x55, table features_m4 existante, T6040 associé au décalage CPU_START_OFF_T6031 (0x88000) et UART initial 0x429200000. Aucun accès aux registres vérifié. Le firmware n’est pas chargé. Les deux images portent le suffixe openboot-t6040-lab.

Le commit PCIe 0f221fc requiert le modèle de registres de T8122 absent de cette base. La sélection du registre PHY et le bit de reset diffèrent. Comparer ba6835d, 9db6940 et 5e9a689 avant d’isoler les changements utiles. Le contrôleur d’interruptions physique et le GIC virtuel restent à valider indépendamment.

## Contrat invité et firmware

Sur les textes J313 épinglés, huit entrées GICC et deux clusters concordent avec la configuration. Les redistributeurs du GIC virtuel commencent à 0xf10000000 pour le chemin 36 bits et occupent 1 Mio. Les six zones réservées contrôlées ne se chevauchent pas. Le nom FixedPcdGet32 dans MADT_Static.aslc mérite un contrôle de la table compilée, la macro du précédent BaseCore ne force pas à elle seule une troncature. Pas de transposition des adresses au M4.

Mu 4ffc4744 exige 636ae5d46b42b6b37d7195f15270999ca620d23d depuis le changement 172217b078. Le serveur du fork et Microsoft ont tous deux répondu « not our ref ». Les six autres dépendances directes sont disponibles. La révision distincte 4ce521db, antérieure à la fusion ANS-DIRECT, référence dcb182ec et conserve les six autres gitlinks. Ses sept références directes ont été vérifiées. Voir mu-pre-ans.txt. Le sous-module libspdm a également été récupéré à 98ef964e. Les dépendances transitives restent à compléter. Aucun remplacement silencieux ni fusion. L’environnement Linux ARM pour Mu reste à préparer.
