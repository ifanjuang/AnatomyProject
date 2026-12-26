# Règles de développement

## Règles agent (Synchronisation Git, Skills & Tests)

- **Synchronisation Git obligatoire avant toute tâche :** exécute `git fetch --all --prune`, `git status -sb`, `git log -n 5 --oneline` et `gh pr list --limit 10` pour éviter tout doublon ou conflit. Crée toujours une nouvelle branche depuis `origin/main` à jour (ou `gh pr checkout <num>` sur une PR existante). Refais `git fetch origin` avant tout `git push` (rebase si trivial, sinon stoppe et signale le conflit).
- **Skills de projet :** vérifie `.gemini/skills/` avant d'agir et applique le `SKILL.md` correspondant au domaine touché.
- **Tests & sobriété en tokens :** cible tes lectures de fichiers et exécute `pytest -q --tb=short --maxfail=3` sur les tests CPU concernés avant tout push. Après 2 échecs consécutifs sur un test, pousse la branche en brouillon (`--draft`) et explique le blocage en commentaire.
- **Sécurité & merge :** ne modifie jamais `.github/workflows/` sans demande explicite. N'exécute `gh pr merge` que sur ordre explicite de l'utilisateur et sur une branche à jour.

## Règles projet & architecture

- Le dépôt AnatomyProject est la cible unique : génération Sharp2, préparation Human Asset Baker, outils de physique et viewer Unreal. Ne pas modifier les anciens dépôts sans demande explicite.
- Toujours lire ARCHITECTURE, ROADMAP, sources.json, les contrats et l'historique du module concerné. Rechercher les implémentations récentes avant de réinventer ; vérifier code, version, licence, formats, conventions et preuve d'exécution. Séparer recherches, hypothèses, CPU, GPU, tests réels et production.
- Un seul arbre de code. Pas de dossier par version, ni de copie de l'ancien moteur pour chaque expérience. Branches/PR courtes, tags de release ; aucune release qualifiée sans rapports.
- Conserver les imports, CLI et contrats existants au premier import. Ne pas déplacer massivement les fichiers avant tests. Les dépendances natives et IA restent isolées. Ne pas installer de versions flottantes ni modifier l'environnement legacy validé par défaut.
- Fidélité morphologique d'abord : aucune source géométrique universelle. SAPIENS XYZ FP32, SHARP natif et DP2/MoGe sont des candidats ; la génération directe sans SHARP et la fusion locale sont des objectifs à qualifier. RGB source immuable. Voir docs/9E_CAMERA_AND_MULTISOURCE.md. Préserver covariances, couches, couleur, profondeur relative. Caméra physique verrouillée lorsqu'elle est fiable ; sinon hypothèses explicites, recalage rigide avant ARAP. Ne pas forcer une reprojection déformante. Préserver les données sources et rejeter localement.
- Ne pas confondre cohérence projective, échelle apprise, exactitude anatomique et validation indépendante. Jamais de publication implicite ; conserver les flags de qualification à false tant que les portes ne sont pas franchies.
- UV0 photo immuable, UV1 anatomique validé, UV2 atlas dérivé ; provenance observé/inféré/généré. Pas de fusion d'identités ou de vues non vérifiées. Ne pas copier des ressources Genesis/MHR/FLAME ou des poids sans droits.
- UE : ML dans des workers externes, format d'échange explicite, unlit par défaut, chargement/streaming avec fences RHI, squelette initial posé fixe par défaut. Pas de promesse de qualification GPU/VR sur CPU.
- Dépôt public : aucune photo personnelle, sortie réelle, chemin personnel, secret, poids, logs bruts, build ou environnement. Fixtures synthétiques documentées seulement.
- Les atlas indexent les observations surfaciques, la géométrie fusionne en 3D canonique. Ne pas écraser RGB original, confondre Ngeom/Nsapiens/Ndetail/Nphys ni diluer une vue HD par une vue moins résolue. Les promotions restent soumises aux gates 9E (voir docs/9E_CLOSURE.md) et à l'état courant de ROADMAP.md.
