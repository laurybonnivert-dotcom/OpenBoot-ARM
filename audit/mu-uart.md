# Console série Mu en laboratoire · 22 décembre 2026

## Diagnostic

Le [pilote Apple de Mu 4ce521db](https://github.com/paulsmir/apple_silicon_platforms_mu/blob/4ce521db34e2af49f22d3a2dd0e0004a40fad680/Silicon/Apple/AppleSiliconPkg/Library/AppleUartSerialPortLib/AppleUartSerialPortLib.c) envoie les octets puis renvoie le nombre restant, donc zéro. Il réactive systématiquement les interruptions. Le blob 1ad7fb86977ee25ff09171e7db15ea5f6ba4cdec porte la licence BSD-2-Clause-Patent. Le [fork NT](https://github.com/NT-for-ASi/apple_silicon_platforms_mu/blob/861dcc490c564bd362197fdd7c30fcf4f7cafd15/Silicon/Apple/AppleSiliconPkg/Library/AppleUartSerialPortLib/AppleUartSerialPortLib.c) garde le même défaut de comptage. Le générateur travaille sur une copie et refuse tout autre blob. Les [gitlinks de fabrication](mu-pre-ans.txt) restent inchangés.

Dans MU_BASECORE dcb182ecc8a20aaf191cfe97fabd31e21e02af01, MdeModulePkg/Universal/SerialDxe/SerialIo.c interprète une écriture courte comme EFI_TIMEOUT. Une erreur pendant l’initialisation de la sortie peut interrompre l’installation des protocoles d’entrée dans TerminalDxe. Le témoin signale un échec de connexion ConIn. La relation de cause à effet reste à confirmer sur le FD corrigé.

Comparaison avec [Terminal.c](https://github.com/tianocore/edk2/blob/master/MdeModulePkg/Universal/Console/TerminalDxe/Terminal.c), [TerminalConIn.c](https://github.com/tianocore/edk2/blob/master/MdeModulePkg/Universal/Console/TerminalDxe/TerminalConIn.c) et le [guide des pilotes UEFI](https://github.com/tianocore-docs/edk2-UefiDriverWritersGuide/blob/main/22_text_console_driver_design_guidelines/222_simple_text_input_protocol_implementation/README.md). Le pilote utilise un événement périodique pour lire les caractères. Les branches de développement servent à la comparaison uniquement. Le contrôle réseau par upstream-status.py a échoué en résolution DNS. L’API GitHub indique une seule évolution sur douze références suivies. La [comparaison WatariBoot](https://github.com/ZonatedCord/WatariBoot/compare/f5f7853258b27d6ec7afbba29e655ac00e84d023...f784b969c2d3961255a3271dcba97fddedcd481c) couvre 42 commits et 83 chemins, sans fichier identifié par son nom comme pilote UART ou minuterie. Aucune reprise de code de ce projet.

## Compilation vérifiée

Le profil par défaut conserve [ses cinq sources](mu-profile.sha256). Avec `--uart`, la sixième source produite conserve la longueur initiale et restaure l’état des interruptions. SHA-256 de cette source après génération, puis du FD de 30 965 760 octets produit par la VM et recopié sur le volume externe.

```text
0632d02537e9d4fd8a1d826baa0ccb0c4fac3e8bbb31815c7a5332ca4703f1e4  AppleUartSerialPortLib.c
9862cf32d404aa175bd7376459f733cbd90d2a58c45c83edeff815ab8e833561  J614s-lab.fd
```

## Essais exécutés

Les deux tests ajoutés au banc Mu comparent les six sources, puis compilent les deux versions de SerialPortWrite devant des registres factices. Le témoin écrit quatre octets et renvoie zéro. Le correctif renvoie la longueur exacte de zéro à quatre octets, conserve les octets nuls et 0xff et respecte les deux états IRQ initiaux.

```sh
. scripts/env.sh
python3 -B scripts/mu_console.py build/mu.anrejl4x build/mu-profile.x7xmff6l/J614s-lab.fd
```

Le support FAT16 du [banc existant](mu-boot.md) contient OBPROBE.EFI. Le seul ordre dans startup.nsh désactive l’écho. Après l’invite, le banc présente la commande dans le registre RX, attend sa lecture puis présente Entrée séparément. Il exige un verdict positif unique après Entrée et une nouvelle invite. Une trace locale reste sous build/. La [suite complète](../TESTS.md) conserve les témoins précédents.

Unicorn 2.1.4 ne fournit pas au banc l’expiration périodique de CNTP. Le banc simule la livraison de l’IRQ 17 au vecteur EL1h de Mu et observe IAR et EOIR. Il laisse le gestionnaire invité et le pilote série consommer les données. Le premier essai sur le témoin a montré des acquittements sans lecture des caractères. Le nouveau FD installe une seconde instance des protocoles de saisie simple et étendue. Le message d’échec de connexion ConIn disparaît. Ce modèle ne valide ni le minutage physique, ni AICv3, ni la transition depuis m1n1, ni le clavier du Mac.

## Stabilisation et résultats

Une injection dès le lancement du shell a provoqué une exception avant l’invite. Certaines reprises très courtes avec un délai en temps réel se sont bloquées dans Unicorn. Le scénario final laisse le shell terminer son compte à rebours. Il suspend la sortie au premier `Shell>`, vide le cache de traduction et reprend par tranches de 100 000 instructions. Il livre une interruption seulement si la file contient des octets et si le processeur peut la recevoir. Ce découpage sert à reproduire le test et ne mesure aucune fréquence matérielle.

Trois exécutions isolées consécutives puis celle de la suite complète ont donné le même résultat. Chacune a consommé 25 octets de commande et un retour chariot, avec six interruptions livrées, six lectures IAR et six écritures EOIR. Le banc exige une séquence équilibrée et laisse le nombre d’interruptions varier.

1. L’invite apparaît sans ouverture de la sonde. Le shell renvoie l’écho de `fs2:\EFI\BOOT\OBPROBE.EFI` avant la touche Entrée.
2. Après Entrée, le journal confirme l’ouverture du fichier EFI. La sonde affiche 12 GICC et un espace GICR de 1,5 Mio, puis émet une seule fois `OB_MU_ACPI_12_OK`.
3. L’invite réapparaît. Les traces restent dans le répertoire local ignoré par Git.
