# Rendez-vous obligatoire pendant la charge · 23 décembre 2026

## Défaut et périmètre du correctif

Dans le [témoin de quarantaine](hv-rendezvous.md), le test `test_mixed_missing` atteint le diagnostic de panique lorsque l’un des absents est encore COMMITTED et qu’un autre est en STOP_REQUESTED. Le banc intercepte la panique avant toute action de redémarrage.

La [variante expérimentale](../port/rv_mixed.patch) accepte la quarantaine terminale si chaque absent est un secondaire connu, déclaré démarré, dans l’un des deux états, et qu’au moins un arrêt a été demandé. Elle conserve les conditions sur le primaire, le verrou et l’absence de sélection d’un CPU. La relance à mi-délai ne vise que les demandes d’arrêt. Un groupe entièrement actif, une réservation incomplète, une cible hors topologie, une cible non démarrée ou un bit non suivi ne peuvent pas déclencher cette nouvelle voie. Le rendez-vous facultatif garde son comportement antérieur.

## Charge puis interruption du calcul

Le [banc Mu](../tests/test_mu_mixed.py) lance la sonde de calcul avec un moteur par cœur. Sur la seconde construction, avec une pause de 250 ms entre les tranches des secondaires, les 12 compteurs ont progressé sur **172 intervalles en 180,15 secondes**. À cet instant, le banc suspend les CPU 9, 10 et 11. Il relit les compteurs après confirmation de la suspension pour exclure le dernier lot en cours. À 181,19 secondes, ces trois compteurs sont figés, les neuf autres ont progressé. La durée est mesurée sur l’hôte.

1. Le banc interrompt les autres moteurs à leur tour. Il vérifie les 12 états COMMITTED et l’absence de demande de fin du calcul. Les tables ACPI et la reprise de la faute mémoire sont vérifiées avant d’engager la quarantaine.
2. Depuis le primaire en EL2, le banc demande l’arrêt des CPU 9 et 11 au gestionnaire compilé. Le CPU 10 reste COMMITTED. Les trois manquent le rendez-vous. La première livraison et la sortie des répondants du masque invité sont simulées.
3. m1n1 relance les deux demandes d’arrêt, conserve le masque initial des trois absents et libère le verrou avant la diffusion terminale. Le primaire et les huit secondaires répondants atteignent WFE.
4. Le banc injecte les FIQ dans l’ordre 10, 11, 9. Après chaque passage par le vecteur compilé, seul le bit du destinataire disparaît du masque invité. Les 12 pages de calcul et les 11 contextes de lancement sont comparés octet par octet. Les états PSCI restent ON. Les 12 moteurs sont finalement observés en attente.

L’expérience se termine en quarantaine. Le calcul interrompu ne fournit pas un résultat final et Mu ne revient pas au shell. Le [témoin sans panne](mu-halt.md) vérifie séparément les résultats et le retour. Le banc détecte encore la panne et pilote les interruptions. La détection autonome par Mu, le routage physique, la cohérence des caches et la récupération après quarantaine restent ouverts.

## Sources et vérifications

Les douze références de [veille](upstream-refs.txt) concordent. La [fabrication m1n1 Windows](https://github.com/paulsmir/m1n1_windows/blob/57541fa9930776f68beefdf5470b7ac2a25faf73/src/hv.c) reste épinglée. Les treize commits supplémentaires de la [branche vGIC](https://github.com/paulsmir/m1n1_windows/blob/896c1cba5723694f5f20952a03e8a2bed79a55ca/src/hv.c) ajoutent des appels de trace AGX dans hv.c, sans corriger ce cas. Le correctif réutilise la quarantaine existante et le masque de m1n1. Le fichier hv.c est sous licence MIT. Les gitlinks artwork 80d14f8b et rust-fatfs 4eccb50d et les dépendances restent inchangés. Deux builds indépendants donnent les mêmes [empreintes](t6040-mixed.sha256).
