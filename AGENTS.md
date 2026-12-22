# Règles du projet

Travailler en français dans /Volumes/VM:IA/OpenBoot-ARM. Contrôler le montage, les fichiers et git status avant écriture. Préserver les autres projets et les modifications locales. Utiliser scripts/env.sh depuis la racine pour les caches. Garder les clones séparés et examiner historique, licences, gitlinks et dépendances avant toute intégration.

Aucune modification de partition, sécurité, démarrage ou firmware. Aucun déploiement matériel sans autorisation explicite. Aucun script tiers à exécuter sans revue. Préférer les tests hors ligne. Ne jamais archiver de numéro de série ou de registre complet.

Mettre à jour STATUS, TESTS et CHANGELOG à chaque étape. Distinguer une annonce, une lecture de code, une compilation, une simulation et une validation physique.

## Réutilisation des travaux publiés

Avant chaque nouveau composant, chercher les implémentations et les tests existants sur le Web, comparer les sources et lancer `python3 -B scripts/upstream-status.py` si le réseau est disponible. Distinguer les branches de développement des révisions de fabrication. Consigner dans audit les liens, révisions, limites et choix de réutilisation. En cas d’indisponibilité, documenter les sources locales et les vérifications à reprendre. Garder les tests ordinaires hors ligne.

## Suivi Git et validation

Pendant les sessions de développement, synchroniser chaque avancée cohérente avec le dépôt privé laurybonnivert-dotcom/OpenBoot-ARM. Vérifier l’URL d’origin, la visibilité privée, les branches distantes et l’état local avant d’écrire. Ne jamais pousser vers les projets amont.

- Partir de develop à jour pour créer une branche courte par tâche (feature/, fix/, test/ ou docs/). Éviter les branches vides créées à l’avance.
- Rester sur la branche de travail tant que l’étape est en cours. Commiter seulement les fichiers relus, avec un message descriptif et les résultats des contrôles. Pousser la branche et comparer son SHA avec GitHub.
- Après validation technique des critères annoncés, intégrer dans develop par un merge --no-ff, relancer les contrôles concernés et vérifier la synchronisation. En cas d’échec, conserver le travail sur la branche et signaler le blocage.
- Réserver main aux jalons validés avec Laury. Présenter le contenu, les tests et les limites avant la fusion. Fusionner seulement le périmètre validé, puis réaligner develop et vérifier les SHA distants.
- Ne pas forcer de push, réécrire l’historique partagé, écraser un changement concurrent ou inclure des clés, caches, clones, journaux de VM et binaires de compilation. Préserver les fichiers de travail de l’utilisateur.
