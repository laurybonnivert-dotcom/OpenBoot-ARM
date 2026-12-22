# De hv_init au shell de Mu · 22 décembre 2026

Le [treizième démarrage](../scripts/mu_init.py) exécute la fonction [hv_init de m1n1](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c#L209-L378) à partir de l’offset 0x18068. Le banc exige un retour vrai, prépare le plan mémoire et les arguments du client assisté, puis appelle [hv_start](mu-start.md) dans la même machine Unicorn. Après ERET, Mu reprend la lecture de PrePi après une faute injectée et une première réparation refusée. Le shell charge OBPROBE.EFI, la sonde valide les tables ACPI à douze entrées et l’invite réapparaît.

## Sélection T6040 dans le vGIC

Le [correctif](../port/start.patch) s’applique uniquement à la copie de compilation de t6040-stop. Le [sélecteur amont](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vgic.c#L2372-L2469) reçoit le cas T6040 et utilise les constantes 42 bits déjà présentes. Le banc exige des champs initialement nuls et relit les trois enregistrements de traduction.

| Zone | Base invitée expérimentale | Taille |
|---|---|---|
| Distributeur | 0x5000000000 | 64 Kio |
| Douze redistributeurs | 0x5100000000 | 12 × 128 Kio |
| ITS | 0x5200000000 | 64 Kio |

Pour [GICR_TYPER](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vgic.c#L1775-L1833), la [conversion existante](../port/topology.c) associe les vCPU 0 à 7 aux mêmes emplacements et les vCPU 8 à 11 aux emplacements 10 à 13. Le [banc](../scripts/mu_start.py) fournit les MPIDR synthétiques dans les cases hôtes. Il vérifie les douze affinités, les numéros logiques et le marqueur de fin. Mu accède encore au plan 36 bits. IROUTER, les affinités inverses, AICv3 et l’acheminement des IRQ via ces trois zones restent à tester.

## Publication de l’ADT hôte avant ERET

Dans [hv_start](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c#L494-L506), [ob_publish_adt](../port/start_adt.h) contrôle l’alignement, la taille arrondie, la plage de 44 bits du banc et le retour de [hv_map_hw](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_vm.c#L410-L413). La relecture par hv_stage2_get_leaf compare chaque page de 16 Kio à sa destination et à ses attributs, y compris dans un bloc de 32 Mio.

En cas d’erreur, m1n1 masque les exceptions, désactive le minuteur physique, retire le CPU de la liste de démarrage et le place en quarantaine. Les [tests](../tests/test_mu_start.py) s’arrêtent sur WFE et vérifient le masque invité nul et l’absence de transfert. Une traduction partielle peut subsister. Aucune réutilisation des pages ni reprise depuis cette quarantaine n’est validée. La [restauration sous verrou](mu-stop.md#restauration-sous-verrou) concerne une autre faute, sur l’ADT invité après l’entrée dans Mu.

## Ce que hv_init effectue et ce que le banc fournit

- Le code compilé initialise les tables une seule fois, enregistre les routes AGX G2 en mémoire, écrit HCR_EL2, construit le vGIC et ses files, calcule les délais et exécute TLBI ALLE1IS. Le banc vérifie l’ordre, les intervalles de démarrage et d’exécution à 5 kHz, le délai de récupération nul et la cadence secondaire à 100 Hz sans ECV. Aucun cœur secondaire ne tourne.
- Le banc simule l’arrêt PCIe, la restauration USB, la réponse SMP, le mode WFE, le chien de garde, l’échec de prévalidation des entrées SPI et [PSCI](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv_psci.c#L335-L358), où le cas T6040 manque. L’affichage externe est inactif. La mémoire, la console et les arbres de démarrage restent synthétiques.
- Le banc redirige VBAR_EL12 et conserve une copie simulée de HACR_EL2. Le modèle retient 0x300800c2039 pour une écriture HCR_EL2 de 0x320800c2039, sans le bit TEA. Le banc contrôle les deux valeurs et laisse HCR_EL2 intact jusqu’à Mu. Il vérifie CNTHCTL_EL2 à 0xc00, puis active les deux bits bas pour permettre au modèle hors VHE d’accéder au compteur et au minuteur.
- Avec TID3 actif, Unicorn a interrompu Mu sur deux lectures d’identifiants. Le banc reconnaît uniquement les instructions MRS attendues dans PrePi et DXE, par adresse et opcode, et fournit les valeurs du modèle. La distribution de ces exceptions à m1n1 reste à valider. Les IRQ du [shell](mu-uart.md) restent injectées.
- Trois retours faux de hv_init sont vérifiés dans les [tests](../tests/test_mu_init.py). La quarantaine préexistante empêche toute initialisation. Un refus des routes interrompt le parcours avant la configuration du vGIC. Un retour SMP négatif est transmis après l’invalidation finale. Le client de test ne lance Mu dans aucun de ces cas.

## Révisions et reproductibilité

Les [douze références](upstream-refs.txt) ont été revérifiées. La construction reste sur paulsmir 57541fa9 (MIT, en-tête vGIC BSD-2-Clause-Patent ou MIT), avec artwork 80d14f8b et rust-fatfs 4eccb50d. Le [test amont des redistributeurs](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_vgic_redist_test.c) complète les contrôles du binaire. Le [développement 9cd80ac6](https://github.com/paulsmir/m1n1_windows/blob/9cd80ac652ac404e92ae279deeaec8c629d7d184/src/hv_vgic.c#L2428) garde le cas T6040 commenté. [NT-for-ASi](https://github.com/NT-for-ASi/m1n1_windows/blob/6dcca4760cd5b1634f3b52f8f741322d6866d991/src/hv.c#L204-L218) publie aussi l’ADT sans vérifier le retour.

Deux extractions indépendantes produisent des images bin et macho identiques. Les [empreintes](t6040-stop.sha256) et les positions des fonctions sont propres à ce profil. Les [instructions de reproduction](../TESTS.md#init-el2) conservent le témoin t6040-lab. Aucun essai physique, démarrage iBoot ou lancement de Windows.
