# Import complet 9E

Le moteur Sharp2 n'est pas disponible comme dépôt distant accessible : le snapshot disponible a été reconstitué à partir de l'archive 500b62d et des cinq correctifs 9E. L'archive publique nettoyée `AnatomyProject-Sharp2-9E-source.zip` contient 730 fichiers source, docs et tests et un manifeste SHA-256. 27 fichiers d'exemples/documentation ont été anonymisés (dont quelques defaults de qualification). 19 tests CPU ciblés ont réussi après anonymisation. L'archive ne contient ni données réelles ni environnements/poids. Elle ne contient pas l'historique Git original.

Le script `tools/import_monorepo.py` importe l'archive puis récupère le commit UE épinglé directement sur GitHub. Il importe le projet UE, les outils Unreal, Human Asset Baker, fixtures, CI et notices/docs sélectionnées. Il vérifie les empreintes des fichiers, ne remplace pas un arbre déjà présent et exige un clone propre. Il ne lance aucune installation. Les deux workflows CPU d'origine sont conservés ; leur CI doit être contrôlée après import. Les fichiers d'Unity et les images de présentation ne sont pas importés.

Depuis un clone neuf (Git et Python 3.10+ nécessaires), exécuter :

```powershell
git clone https://github.com/ifanjuang/AnatomyProject.git
cd AnatomyProject
python tools/import_monorepo.py --sharp2-archive "Q:\GS_Tools\AnatomyProject-Sharp2-9E-source.zip" --commit
git status
git push origin main
```

Le script ne pousse pas seul. Le push reste fast-forward et refusé si main a avancé. Ne jamais utiliser --force. La licence UE est conservée à `docs/upstream/splatviewer/LICENSE.md`. Aucun droit de redistribution supplémentaire n'est accordé pour les modèles ou assets. Si la source privée StableSplat entière est nécessaire, auditer son périmètre et ses droits avant toute publication sur ce dépôt public.

Une fois l'import vérifié, lancer la qualification des modules séparément et choisir un tag pré-release. Pas de tag avant un état complet. Le futur 9F sera importé par l'utilisateur dans le même arbre.

## Correctif d'import Windows

L'import lit désormais les blobs originaux via `git cat-file --batch`. Les archives Git peuvent transformer les fins de ligne et les marqueurs export-subst ; leurs octets ne sont donc pas nécessairement ceux du blob stocké. Les SHA Git et SHA-256 restent contrôlés, et les attributs des composants importés désactivent la conversion automatique de texte. Après un échec avant écriture et un `git status` propre, exécuter `git pull --ff-only origin main` puis reprendre la même commande d'import avec la même archive. Aucun nouveau téléchargement de Sharp2 n'est requis.
