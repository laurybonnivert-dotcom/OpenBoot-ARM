# Appels PSCI simultanés et interruptions retardées · 23 décembre 2026

## Défaut reproduit et correction

Sur le [témoin avec quarantaine](hv-rendezvous.md), le CPU 0 lit OFF puis le banc le suspend à l’entrée de `ob_available`. Le CPU 1 réserve le même secondaire, publie son contexte et termine CPU_ON avec succès. À sa reprise, le CPU 0 trouve la case occupée et reçoit DENIED (−3). À cet instant, la cible attend encore son entrée. Le [profil corrigé](../port/psci_parallel.patch) rejoué dans le même ordre renvoie ON_PENDING (−5).

La réservation passe par une seule transition atomique de FREE à PREPARE pour chaque emplacement. La validation des adresses précède la réservation. Dès PREPARE, AFFINITY_INFO signale le démarrage, même si la publication du statut PSCI est encore en cours. Seul le gagnant peut écrire le contexte. Un concurrent relit l’état si sa réservation échoue. Une case annulée reste réservée au destinataire tardif.

La [boucle SMP de référence](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/smp.c) acquitte l’IPI puis appelle la fonction publiée. La variante utilise des lectures et écritures atomiques pour le compteur et la commande. Après acquittement et avant l’appel, le secondaire vérifie l’annulation ou la quarantaine. Si la commande n’est plus valable, il rejoint WFE sans exécuter la fonction. L’émetteur revérifie la quarantaine entre les commandes.

## Contrôles et limites

- Le [banc natif](../tests/psci_contend.c) synchronise onze fils après leur lecture de OFF et avant la réservation. Il exécute les fonctions C extraites des deux en-têtes vérifiés par empreinte. La topologie, la présence du CPU et l’envoi SMP sont simulés. Chacune des 32 séries de CPU_ON 32 et 64 bits produit un succès, dix ON_PENDING et une seule publication conforme au gagnant.
- Le [banc EL2](../tests/psci_overlap.py) exécute le binaire complet avec des états initiaux préparés. Il pilote les points de suspension, l’horloge et la livraison des IPI. Pour deux appels sur la même cible, les moteurs Unicorn partagent la RAM mais ne garantissent pas entre eux l’atomicité de CASAL. Le banc sérialise uniquement cette instruction. Les deux cibles distinctes sont testées sans ce verrou.
- Le [parcours Mu](../tests/mu_psci_parallel.py) vérifie d’abord les 55 appels et le retour au shell après la demande d’arrêt non confirmée. Sur dix moteurs EL1 indépendants, il réutilise ensuite le SMC de la sonde EFI avec les arguments du banc. Une barrière rassemble les dix contextes dans le traitement PSCI compilé. Cinq consultations du CPU 11 renvoient ON et cinq demandes de démarrage renvoient ALREADY_ON. Les onze démarrages initiaux restent émis successivement par le CPU 0.
- Le banc installe VBAR_EL2 sur les moteurs secondaires qui commencent au milieu de la boucle SMP. Sans cette préparation, le premier SMC secondaire provoquait une exception Unicorn. Le scénario reprend la [quarantaine](hv-rendezvous.md) puis injecte une FIQ tardive par le vecteur compilé du CPU 11. Son bit est retiré par la cible. Les douze moteurs ont atteint WFE. Le diagnostic d’absence, la page, les arguments et STOP_REQUESTED restent conservés. Aucun retour en EL1 ni état OFF inventé.

La réception physique par AICv3, la cohérence des caches et la durée réelle des interruptions ne sont pas validées. Il reste à provoquer une expiration entre le dernier contrôle de la commande et son exécution, puis à étudier les commandes déjà en cours. Un cœur en quarantaine reste indisponible pour la session. Le blocage pendant une charge soutenue relève encore du banc.

## Sources comparées

La veille réseau des douze références concorde. Le [superprojet](https://github.com/paulsmir/windows-on-m1/tree/c507c8d00f6617a47814d6ce76a798342e3279f7) épingle [m1n1 Windows 57541fa](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_psci.c). La [branche de développement](https://github.com/paulsmir/m1n1_windows/blob/9cd80ac652ac404e92ae279deeaec8c629d7d184/src/hv_psci.c) conserve la même boucle SMP et les différences de hv_psci.c concernent le reset. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d ne changent pas. Les fichiers amont smp.c et hv_psci.c sont respectivement sous MIT et MIT ou BSD-3-Clause.

[Trusted Firmware-A](https://github.com/ARM-software/arm-trusted-firmware/blob/master/lib/psci/psci_private.h) documente la concurrence de CPU_ON sur une cible commune. Le [cas de démarrage anticipé](https://github.com/ARM-software/tf-issues/issues/451) décrit un autre ordre de publication à surveiller. Le profil de laboratoire réutilise son arbitrage atomique par cible, sans copier de code externe ni attendre le retour d’un autre demandeur.
