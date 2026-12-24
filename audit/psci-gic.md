# Charge à douze cœurs avec PSCI, SGI et minuteurs

Le 24 décembre 2026, le [banc combiné](../tests/test_psci_gic.py) réunit les [appels PSCI de Mu](psci-timer.md) et le [pilote GICv3](gicv3-sgi.md) dans une même exécution. Le [profil m1n1](t6040-multi.sha256) a produit des images BIN et Mach-O identiques lors de deux constructions indépendantes. [Procédure](../BUILD.md#multi-build) · [Mesures](../TESTS.md#psci-gic).

## Ce que fait le firmware

Le shell exécute la sonde EFI sur le disque virtuel. Elle lit les tables actives et les douze GICR_TYPER, puis appelle PSCI par SMC. Les onze CPU_ON sont émis par le primaire. La sonde observe onze réponses ON_PENDING avant la libération des secondaires et vérifie ensuite les onze états ON. Le banc contrôle les barrières d’admission, les entrées en EL1 et les 50 appels SMC. Le primaire continue de calculer dans Mu.

Chaque [secondaire](../port/mu_gic_load.S) configure sa trame privée, active le groupe 1 et réarme CNTP. Le banc vérifie les calculs et les acquittements de minuteur de chaque cœur toutes les secondes. Il contrôle aussi la somme finale de chaque calcul. Les compteurs de lots évoluent à des vitesses différentes car les onze fils secondaires font des pauses de 250 ms entre leurs tranches. La durée mesurée est celle de l’hôte.

## Un cycle de quatre secondes

| Phase | Action des invités | Contrôle du banc |
|---|---|---|
| 1 | Les CPU 1 et 2 écrivent ICC_SGI1R_EL1 pour le CPU 11, avec les INTID 5 et 7 masqués. | Les deux demandes se rejoignent dans le gestionnaire EL2. Le CPU 11 lit les deux bits en attente sans les acquitter. |
| 2 | Le CPU 3 écrit les priorités puis active les deux SGI à distance. | Le mot relu vaut `0x60004000`. Le CPU 11 acquitte 5 puis 7 et contrôle ICC_RPR_EL1 pour chaque IRQ. |
| 3 | Les CPU 1 et 2 renvoient les SGI avec la cible active. | Un acquittement de chaque identifiant, dans un ordre libre. Aucun sur les autres CPU. |
| 4 | Le CPU 3 écrit ICENABLER0 en incluant aussi le bit du minuteur. | La lecture d’ISENABLER0 donne `0x20000`. Les SGI sont désactivées et le PPI 17 continue. Le cycle suivant vérifie le masquage effectif. |

Le banc publie le numéro de phase dans la page du primaire. Une barrière à deux participants dans le gestionnaire SGI impose que les deux requêtes soient en cours avant de poursuivre. Elle ne prescrit ni leur ordre d’exécution ni le nombre d’IPI. Les IPI peuvent fusionner sur un seul bit. Le test distingue les émissions, les acquittements IPI et les SGI réellement traitées. Il refuse les erreurs de route, les demandes résiduelles et toute livraison sur une mauvaise cible.

## Modifications et diagnostics

- Le [profil EL2](../port/lab_multi.patch) convertit la trame logique 11 en emplacement hôte 13. Pour les cibles admises, les écritures distantes alignées de 32 bits couvrent les priorités SGI et les bits SGI de ISENABLER0 et ICENABLER0. Les mises à jour atomiques précèdent une barrière et une IPI. La cible revoit ses propres registres de liste. Les accès distants de ce sous-ensemble à une cible indisponible renvoient zéro en lecture et ignorent l’écriture.
- Le [moteur du banc](../scripts/uc_irq.py) accepte plusieurs sources par cible. La traduction TCG utilise le chemin parallèle pour les opérations atomiques sur la RAM commune. Le premier essai s’arrêtait dans le verrou de cartographie pendant hv_init. Activer les opérations atomiques 64 bits dans la compilation Darwin ARM64 a permis de franchir ce verrou.
- Un premier câblage avant restauration des contextes perdait les routes. Les retours d’IRQ du minuteur pouvaient encore vider les SGI en attente. Le contrôle des émissions a détecté cette erreur malgré des calculs et des compteurs SGI corrects. Les onze moteurs se connectent désormais après restauration et avant activation des minuteurs.
- Le message de déchargement d’AcpiPlatformDxe déjà documenté dans le [profil minuteur](psci-timer.md) apparaît à une adresse différente avec GICv3. Le banc contrôle le GUID et l’adresse du profil avant la sonde. Il refuse toute erreur de lancement ultérieure.

## Sources et limites

Les douze références amont ont été contrôlées sans changement des révisions de fabrication. Le profil conserve [Mu 4ce521db](https://github.com/paulsmir/apple_silicon_platforms_mu/tree/4ce521db34e2af49f22d3a2dd0e0004a40fad680), [m1n1 57541fa9](https://github.com/paulsmir/m1n1_windows/tree/57541fa9930776f68beefdf5470b7ac2a25faf73/src) et son [test du masque concurrent](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/tests/hv_sgi_pending_test.c). La comparaison avec [Arm GIC](https://documentation-service.arm.com/static/620531b00ca305732a3a5c10) et [KVM](https://codebrowser.dev/linux/linux/arch/arm64/kvm/vgic/vgic-mmio.c.html) a guidé le choix de vérifier les identifiants en attente par cible. Le banc réutilise le masque de m1n1 et les primitives de [TCG dans Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/blob/2.1.4/qemu/tcg/tcg-op.c).

Le FD UART est adapté en mémoire pour les adresses 42 bits. PrePi, le transport SMP et les registres Apple restent partiellement simulés. Le test porte sur deux émetteurs SGI et un troisième écrivain GICR vers une cible. Restent à éprouver les écritures concurrentes sur le même mot GICR, la saturation des registres de liste et le retrait d’une cible pendant un envoi. Le disque contient la sonde EFI. Aucun chargeur Windows ni démarrage physique n’a été testé.
