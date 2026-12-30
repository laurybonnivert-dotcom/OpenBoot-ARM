# Détection du clavier USB sous Mu et Windows PE ARM64

## 30 décembre 2026 · Activité pendant une commande

Le [suivi des CPU](../tests/winpe_pair.py) reprend les compteurs d’acquittement existants du vGIC. Quand le terminal accepte une ligne, le banc relève les compteurs des minuteurs, du SPI 857 et du clavier avant le premier appui. Après vérification visuelle de la réponse et de la nouvelle invite, il exige une progression de chaque minuteur, au moins une interruption USB, la suite complète des rapports attendus et un clavier au repos. Deux commandes lues dans le même tour du terminal ont des intervalles distincts.

Les tests hors média simulent la perte d’activité de chacun des CPU, l’absence du SPI, un rapport erroné et une correction suivie immédiatement de la commande suivante. Le nombre d’interruptions peut inclure d’autres événements du contrôleur. La comparaison porte donc sur la séquence exacte des rapports et sur la progression des compteurs. Le contrôle amont retrouve dix références stables. Les deux écarts AsahiLinux/m1n1 et WatariBoot restent exclus de la fabrication.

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

## Première saisie dans Windows PE

Sur la révision `0cd1998`, le pilote a repris le port après `smss.exe`, reçu les 63 octets du descripteur de rapport, demandé des lectures sur le point 0x81 et envoyé SET_REPORT pour les voyants. Les retours au mode utilisateur et les lancements de `cmd.exe` puis de `wpeinit.exe` ont été observés. Deux relevés de l’invite vide à 134 px ont autorisé la frappe à +1 172,3 s depuis l’entrée NT. Ce contrôle visuel ne donne pas le code de sortie de `wpeinit`.

Les deux premières réponses ont été reconnues dans le framebuffer. Sur la troisième ligne, le préfixe `eechho` et les espaces répétés ont empêché la validation. Le banc a retenu Entrée. Les 42 rapports remis et les 91 acquittements sont cohérents avec deux commandes complètes et quatorze caractères sans validation. Le délai de 1 300 s a expiré pendant une attente WFI. Cette exécution est donc un échec du scénario complet.

Le scénario suivant conserve la même image et les mêmes empreintes de glyphes. Le délai entre deux frappes porte désormais sur la frappe suivante. Le rapport nul peut partir dès que l’événement précédent a été consommé, au lieu de dépendre d’une attente de 120 ms côté hôte. Le test unitaire contrôle cette distinction avec un événement en attente, puis libéré. Un autre test parcourt deux fois la fin de la file d’événements avec 44 rapports. Le profil USB dispose du même budget de 1 500 s que le profil de console.

## 30 décembre · Relâchement pendant les attentes multicœurs

La [première session guidée à quatre CPU](../TESTS.md#winpe-quad-guide) a produit deux doublons malgré un nombre de rapports conforme. La sonde de saisie dépendait des réarmements de CNTV sur le primaire. En complément de la sonnette xHCI et de cette sonde, la boucle d’émulation vérifie désormais la file HID à la fin de chaque tour. Le rapport suivant attend que le précédent soit consommé et qu’un transfert IN soit disponible. Le test ne modifie ni le délai de répétition Windows ni ses pilotes.

En cas d’écho incorrect pendant au moins cinq secondes, le banc reconnaît jusqu’à quatre cellules adjacentes répétées. Les commandes du menu ne contiennent pas deux glyphes identiques consécutifs. Le contrôle compare l’empreinte des glyphes sans doublons au texte attendu et vérifie aussi l’historique et la zone vide. Cette comparaison autorise uniquement l’effacement par Retour arrière. Avant une unique nouvelle tentative, la vraie invite vide doit réapparaître. Entrée exige toujours la ligne exacte à l’écran. Un écart persistant en cours de frappe ou de réponse arrête le test après 45 s d’observation. Les pauses au menu restent possibles.

La détection a été rejouée sur la capture initiale. La séquence d’effacement et de nouvelle frappe a été testée sur des données synthétiques. Le second démarrage Windows a réussi sans déclencher cette reprise. La durée réelle de maintien des touches du premier incident reste inconnue.

## Résultat après correction

La révision `995e16e` a terminé le [test complet](../TESTS.md#mu-hid) avec le code 0 à travers le contrôleur XHC1. Après les 49 interruptions d’initialisation, 44 rapports ont été transmis et 44 interruptions supplémentaires acquittées. Les 22 appuis sont chacun suivis d’un rapport nul. Le dernier retour à l’invite a été vérifié avec l’historique des trois commandes, y compris les espaces et les chiffres de `echo test 6040`. La réponse était `test 6040`. Le premier test et le second ont utilisé le même WIM, dont l’empreinte est contrôlée par le chargeur.

## Limites

Le périphérique émulé ne modélise qu’un clavier pleine vitesse et un seul emplacement xHCI. La mise en veille du lien et le réveil distant ne sont pas reproduits. L’application UEFI et Windows utilisent deux démarrages séparés. Le profil Windows active uniquement le CPU 0 sur une image en anglais. Le mode automatique vérifie trois commandes fixes, le mode interactif propose quatre commandes et un essai de correction. Aucun accès aux touches, aux ports USB ou au disque de démarrage physiques.

## Session interactive par USB

Le lecteur reprend le principe de [winpe_terminal.py](../tests/winpe_terminal.py) et le contrôle de l’affichage du [scénario QEMU](../scripts/winpe_hid.py). Le clavier de QEMU reçoit les événements d’appui et de relâchement via QMP. Le [banc Mu](../tests/winpe_usb.py) encode chaque touche en usage HID et attend les transferts de l’invité. La saisie se fait ligne par ligne sans capture globale du clavier. Aucun texte n’est interprété par le système hôte.

Les empreintes de `dir /b cmd.exe` et de la réponse `cmd.exe` proviennent des cellules de la console Mu d’un essai antérieur sur la même version. Le scénario de correction utilise l’empreinte de `vev` du témoin QEMU. Avant chaque Entrée, le test exige une ligne conforme et l’absence de texte inattendu en dessous. La réponse doit ensuite apparaître avec une nouvelle invite. Les essais synthétiques couvrent les saisies fragmentées, un flux fermé en milieu de ligne, le refus des commandes composées et la correction par Retour arrière.
