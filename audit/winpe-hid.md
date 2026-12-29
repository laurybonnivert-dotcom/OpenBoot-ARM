# Clavier USB dans WinPE ARM64 · 29 décembre 2026

## Ce que mesure le banc

L’essai démarre le [média Microsoft en-US](winpe.md) sur la machine `virt` avec EDK2, GICv3, un CPU sous TCG et 2 Gio de RAM. Les empreintes de BOOTAA64, BCD, SDI et du WIM sont contrôlées avant construction du disque GPT/FAT32 en lecture seule. La copie de travail des variables EDK2 et le disque disparaissent à la fermeture. Le clavier virtuel est le seul périphérique de saisie ajouté. Aucun réseau, répertoire partagé, clavier hôte transmis ou disque physique dans la VM.

Le [pilote du test](../scripts/winpe_hid.py) envoie les appuis et relâchements par QMP sur des tubes privés. Il relit les pixels de ramfb. Rien n’est ajouté au WIM. La [sonde de console du banc Mu](winpe-nt.md) conserve son utilité pour suivre les retours des API et le défilement. Ici, le retour de l’invite est visible, le code de sortie de `wpeinit` reste inconnu.

## Références et choix

- [Machine virt](https://www.qemu.org/docs/master/system/arm/virt.html), [USB](https://www.qemu.org/docs/master/system/devices/usb.html) et [protocole QMP](https://www.qemu.org/docs/master/interop/qemu-qmp-ref.html). Les interfaces ont été vérifiées dans l’archive QEMU 11.2.0 [épinglée](qemu-deps.sha256), avec EDK2 stable202608. Le banc [ACPI](qemu.md) utilise le profil initial. Il expose les événements de saisie, mais la commande `screendump` dépend de Pixman dans `qapi/ui.json`. Le profil séparé `hid` active Pixman 0.46.4 déjà présent.
- Dans cette archive, `tests/qtest/usb-hcd-xhci-test.c` exerce le contrôleur. `hw/usb/dev-hid.c` et `hw/input/hid.c` fournissent le clavier. Leur réutilisation permet de tester Windows de bout en bout sur un contrôleur virtuel générique. Aucun code tiers recopié.
- [Pile clavier HID Microsoft](https://learn.microsoft.com/en-us/windows-hardware/drivers/hid/keyboard-and-mouse-hid-client-drivers). Le média contient notamment USBXHCI, USBHUB3, hidusb, hidclass, kbdhid et kbdclass. La sortie vidéo permet de vérifier le résultat de la frappe. Elle ne trace pas les appels de chaque pilote.
- Comparaison amont du 29 décembre, dix références stables, deux évolutions à examiner pour AsahiLinux/m1n1 et WatariBoot. Révisions de fabrication conservées.

## Contrôle visuel automatisé

Le profil 800 × 600 commence à x = 8 et y = 102. Le pixel x = 775 appartient à la bordure. Les empreintes SHA-256 portent sur 13 rangées RGB de cellules 8 × 16, comparées au rendu de référence du même WinPE sur Mu. Le motif de `vev` reprend le premier v à la place du r. Le test vérifie les lignes précédentes, les espaces vides et le curseur complet ou absent. Une frappe manquante bloque Entrée. Une réponse différente ou une invite ancienne bloque la commande suivante. Un changement de police, de langue ou de résolution impose de revoir les références.

Le profil cible m1n1/Mu garde XHC1 désactivé. Il reste à modéliser les accès au contrôleur, ses files de transfert et ses interruptions dans ce profil, puis à y reproduire la même séquence. Cet essai ne valide ni le contrôleur Apple, ni le clavier intégré, ni le démarrage physique du Mac.
