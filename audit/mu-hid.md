# Détection du clavier USB sous Mu et Windows PE ARM64

## Bancs du 29 décembre 2026

Les deux essais de cette étape utilisent m1n1, Mu 42 bits et un modèle USB dans le moteur ARM64 local. Le premier démarre une [application UEFI](../port/hid_probe.h). Le second démarre directement le média WinPE en-US 26100 avec le [profil combiné](t6040-winpe-usb.sha256). Il garde XHC1 actif dans la DSDT et un seul processeur activé dans la MADT. La [procédure](../BUILD.md#mu-hid) ne lance ni QEMU, ni sonde dans le WIM, ni saisie par API de console.

## Conception

- La [spécification HID 1.11, annexes B et E](https://www.usb.org/sites/default/files/documents/hid1_11.pdf) sert de référence pour le clavier de démarrage. Le profil de test émule un clavier USB 2 pleine vitesse avec une interface de classe 3, sous-classe 1, protocole 1. Le descripteur de rapport de 63 octets décrit les modificateurs, six usages clavier et les voyants. Les identifiants sont synthétiques.
- Comparaison avec [dev-hid.c](https://github.com/qemu/qemu/blob/master/hw/usb/dev-hid.c), [hcd-xhci.c](https://github.com/qemu/qemu/blob/master/hw/usb/hcd-xhci.c) et [le test xHCI de QEMU](https://github.com/qemu/qemu/blob/master/tests/qtest/usb-hcd-xhci-test.c) dans l’archive [11.2.0](qemu-deps.sha256). Le test tiers configure les contextes et les anneaux. Le modèle de transfert sert de référence pour les événements de fin de données et de statut. Le banc local implémente uniquement le chemin utilisé par le clavier.
- Les sources et les révisions de la [route 857](mu-xhci.md) sont conservées. La comparaison amont relève dix références stables. Les évolutions d’AsahiLinux/m1n1 et de WatariBoot restent à examiner.
- Le [modèle USB](../scripts/mu_keyboard.py) traite les requêtes de contrôle sur EP0, puis les lectures sur le point d’entrée 0x81. Les adresses DMA du profil NT sont limitées aux deux banques de RAM émulée. La banque basse est traduite vers son stockage distinct. Le périphérique signale ses événements par l’AIC virtuel et le SPI 857.
- La [vérification de saisie](../tests/winpe_usb.py) utilise uniquement les rapports de huit octets et les pixels du framebuffer. Les empreintes des glyphes sont celles du [banc témoin](winpe-hid.md). Une commande est envoyée après l’invite stable. La touche Entrée est conditionnée à la vérification de la ligne entière. Les réponses et le retour de l’invite sont contrôlés avant la commande suivante.

## Diagnostic

Le pilote Windows écrit le bit EHB dans ERDP dès la préparation de la file. Le premier essai interprétait ce bit d’acquittement comme un décalage d’adresse. Après correction, le noyau a pris trois interruptions 857 et a demandé les 64 premiers octets du descripteur de périphérique. La première lecture EP0 s’est interrompue car le modèle attendait le statut juste après les données. Le modèle accepte désormais un TRB Event Data intermédiaire.

Lors de la reprise du port, le premier modèle de l’AIC a laissé une interruption en attente. Un essai avec connexion différée à `wininit.exe` a reproduit le blocage avec un événement et zéro acquittement. Le contrôle de fin d’essai situait le PC au vecteur IRQ de m1n1. Le profil USB réserve maintenant une page MMIO à l’AIC émulé. Une lecture valide acquitte et masque la source. Une réouverture ne la signale de nouveau que si le contrôleur maintient le niveau haut.

Avec cette page, le pilote a repris le port après `smss.exe` et m1n1 a traité 12 interruptions sur 12. La commande Address Device suivante a révélé une distinction nécessaire. Le bit BSR permet de préparer EP0 avant la remise à zéro du port. Une commande d’adressage sans ce bit exige toujours un port activé. L’essai qui suivait ce changement a rencontré le point d’arrêt de `KeBugCheckEx` après 11 interruptions, sans code d’erreur conservé. Le banc journalise désormais l’arrêt dès sa détection.
