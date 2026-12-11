# Règles de développement

- Le dépôt AnatomyProject est la cible unique : génération Sharp2, préparation Human Asset Baker, outils de physique et viewer Unreal. Ne pas modifier les anciens dépôts sans demande explicite.
- Toujours lire ARCHITECTURE, ROADMAP, sources.json, les contrats et l'historique du module concerné. Rechercher les implémentations récentes avant de réinventer ; vérifier code, version, licence, formats, conventions et preuve d'exécution. Séparer recherches, hypothèses, CPU, GPU, tests réels et production.
- Un seul arbre de code. Pas de dossier par version, ni de copie de l'ancien moteur pour chaque expérience. Branches/PR courtes, tags de release ; aucune release qualifiée sans rapports.
- Conserver les imports, CLI et contrats existants au premier import. Ne pas déplacer massivement les fichiers avant tests. Les dépendances natives et IA restent isolées. Ne pas installer de versions flottantes ni modifier l'environnement legacy validé par défaut.
- Fidélité morphologique d'abord : SAPIENS XYZ FP32 candidat, SHARP apparence native, DP2/MoGe détails conditionnels. Préserver covariances, couches, couleur, profondeur relative. Caméra physique verrouillée lorsqu'elle est fiable ; sinon hypothèses explicites, recalage rigide avant ARAP. Ne pas forcer une reprojection déformante. Préserver les données sources et rejeter localement.
- Ne pas confondre cohérence projective, échelle apprise, exactitude anatomique et validation indépendante. Jamais de publication implicite ; conserver les flags de qualification à false tant que les portes ne sont pas franchies.
- UV0 photo immuable, UV1 anatomique validé, UV2 atlas dérivé ; provenance observé/inféré/généré. Pas de fusion d'identités ou de vues non vérifiées. Ne pas copier des ressources Genesis/MHR/FLAME ou des poids sans droits.
- UE : ML dans des workers externes, format d'échange explicite, unlit par défaut, chargement/streaming avec fences RHI, squelette initial posé fixe par défaut. Pas de promesse de qualification GPU/VR sur CPU.
- Dépôt public : aucune photo personnelle, sortie réelle, chemin personnel, secret, poids, logs bruts, build ou environnement. Fixtures synthétiques documentées seulement.
- L'utilisateur intégrera 9F ensuite. Ne pas l'anticiper en modifiant les comportements 9E.
