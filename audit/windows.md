# Windows-on-M1 · relevé du 21 décembre 2026

Mise à jour après clonage : voir local.md pour les vérifications locales qui remplacent les constats Web initiaux.

## Ce que l'on peut reprendre

Le [dépôt principal](https://github.com/paulsmir/windows-on-m1) cible uniquement le MacBook Air 2020 J313 (T8103). La chaîne comprend un hyperviseur EL2 dérivé de m1n1 qui présente un GICv3 virtuel, Project Mu avec des tables ACPI et Windows ARM64. Les tests de cohérence entre ces couches sont de bons candidats au portage. L'édition Pro ne fait pas l'objet d'une validation distincte identifiée ici.

Le code de [GuestLayout.validate](https://github.com/paulsmir/windows-on-m1/blob/main/guest_layout.py#L613-L685) impose exactement huit CPU, un fichier J313 par défaut et un alignement de 16 Kio. Pour J614s, conserver la validation du profil J313 et créer un profil séparé. Contrôler les CPU exposés dans la MADT, les redistributeurs virtuels, les réservations mémoire EL2 et UEFI, puis PCIe et les interruptions. Ne reprendre aucune adresse J313 par défaut.

## Révisions à contrôler

La [déclaration Git](https://github.com/paulsmir/windows-on-m1/blob/main/.gitmodules) indique deux URL. Les liens de l'arbre principal donnent les identifiants ci-dessous.

| Chemin | Dépôt de paulsmir | Révision |
|---|---|---|
| m1n1_windows | [m1n1_windows](https://github.com/paulsmir/m1n1_windows) | 57541fa9930776f68beefdf5470b7ac2a25faf73 |
| mu | [apple_silicon_platforms_mu](https://github.com/paulsmir/apple_silicon_platforms_mu) | 4ffc47444fce1f6bdc31f5082278b5d023a537ef |

Le SHA du superprojet, son graphe de commits et les dépendances récursives restent à vérifier localement. Le contrôle hors ligne `python3 -B audit/check_windows.py upstream/windows-on-m1` lit les liens et URL du commit HEAD. Il ne valide ni le contenu des sous-modules, ni leur provenance cryptographique, ni les modifications du répertoire de travail. Trois tests sur dépôts synthétiques ont réussi avec `python3 -B audit/test_windows.py` (conformité, URL modifiée, révision modifiée).

## Résultats rapportés par l'auteur

- Le [journal](https://github.com/paulsmir/windows-on-m1/blob/main/CHANGELOG.md) décrit le bureau Windows avec huit cœurs en mode assisté et un pont NVMe synthétique. L'[historique technique](https://github.com/paulsmir/windows-on-m1/blob/main/documentation/DEVELOPMENT_HISTORY.md) explique pourquoi vérifier aussi les modules effectivement liés dans le fichier ELF et les tables incluses dans FVMAIN.Fv.
- Le README de décembre annonce AppleAns 0.4.8.9, AppleBcmWlan 0.1.72.0 pour BCM4378 et AppleAgx 30.0.3086.0 pour Direct3D. Ces résultats proviennent de l'auteur et restent à reproduire.
- Le [point du 17 décembre](https://github.com/paulsmir/windows-on-m1/blob/main/docs/STANDALONE_BOOT.md) situe le dernier démarrage autonome documenté en août avec le pont NVMe, sans GPU accéléré, Wi-Fi ou pilote SSD natif. Le profil enrichi nécessite encore une validation autonome. La branche expérimentale standalone/standing-port au commit da116beb5c4a1d270983490a51079643b91901f4 diffère du lien principal. Les jalons M1 à M5 de ce document désignent des étapes du travail sur J313.

## Compilation et licence

Le [guide](https://github.com/paulsmir/windows-on-m1/blob/main/documentation/BUILD.md) exige Homebrew Clang 22.1.8 pour m1n1, make, dtc, Rust aarch64-unknown-none-softfloat, Python 3.10 à 3.12 et Linux ARM en conteneur pour Mu. Le [Dockerfile](https://github.com/paulsmir/windows-on-m1/blob/main/Dockerfile.build) utilise Ubuntu 24.04. Le guide rapporte un échec avec m1n1 compilé entièrement dans le conteneur. Le profil autonome enrichi attend un firmware Mu J313 précis et déjà compilé. Aucun de ces profils ne vaut validation sur J614s.

[Licence racine MIT](https://github.com/paulsmir/windows-on-m1/blob/main/LICENSE), © 2026 paulsmir. Conserver la notice et le texte de permission pour toute reprise substantielle. Vérifier séparément les licences des sous-modules, de Mesa et des binaires. Aucun code tiers incorporé dans les deux outils d'audit.
