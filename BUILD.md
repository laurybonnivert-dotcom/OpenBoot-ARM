# Compilation locale

Depuis /Volumes/VM:IA/OpenBoot-ARM sur macOS ARM64 avec Xcode, Git et Python 3.

```sh
. scripts/env.sh
sh scripts/build.sh
sh scripts/test.sh
```

Apple Clang 21 compile port/profile.c en objets ELF AArch64 et COFF Windows ARM64 sans bibliothèque système cible. Seule la bibliothèque Mach-O de test est liée et chargée sur macOS. Les résultats restent dans build. Les variables de cache sont locales au shell.

Python 3.14 refuse venv sur ce chemin à cause du séparateur deux-points. Un environnement auxiliaire a été créé via `/usr/bin/python3 -m venv --without-pip .venv` avec Python 3.9.6. Utiliser directement .venv/bin/python sans activation. Les tests utilisent python3 et la bibliothèque standard. Ne pas ajouter le chemin du volume à PATH. Pour les outils qui le nécessitent, prévoir un alias par lien temporaire sans deux-points et vérifier les chemins résolus.

## Référence J313

`sh scripts/fetch.sh` tente les clones HTTPS sans extraction, contrôle les deux gitlinks du superprojet et compare les HEAD. Les clones existants sont conservés sans mise à jour. Le script ne récupère pas les dépendances récursives. Il faut d’abord contrôler les révisions selon [l’audit](audit/windows.md), y compris les quatre dépendances Mu divergentes. Les HEAD ne remplacent pas les versions épinglées.

Le clonage échoue avant la compilation. Clang Homebrew 22.1.8, LLD, Rust avec cible aarch64-unknown-none-softfloat, dtc et Python 3.10–3.12 restent à préparer pour cette référence. Vérifier séparément le conteneur Linux ARM de Mu. Ne pas utiliser de cible de déploiement.
