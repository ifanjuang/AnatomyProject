# Sharp2 0.3.0-dev3 — diagnostic et pilote HD

Archive consolidée : dev2 + validation + worker isolation + safe export + nouveau pilote HD. Elle ne contient ni environnements virtuels, ni poids, ni dépôts externes. Extraire par-dessus l'installation existante lorsque LichtFeld est fermé. Ne pas relancer setup.ps1 sur le worker déjà validé. L'import automatique reste neutralisé dans l'interface.

## Diagnostic de l'arrêt de LichtFeld

Tester d'abord la même génération dans LichtFeld avec l'import automatique neutralisé. Si la fenêtre reste ouverte, tester l'import natif du PLY dans une scène vide. `worker_logs/host-completion.log` permet de localiser la finalisation du panneau. Si l'import natif échoue, collecter les événements Windows et les logs de LichtFeld. Aucun test GPU de ce pilote ne requiert que LichtFeld soit ouvert.

## 1 — Audit de PLY sans charger LichtFeld

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "Q:\GS_Tools\Sharp2\diagnose-hd.ps1" -Job "Q:\Inputs\ComfyUI_00037__Sharp2\20261126-115502-150e5224"
```

Vérifie le schéma, la longueur exacte des PLY binaires à propriétés scalaires (autres dispositions via plyfile), le nombre de points, les coordonnées et coefficients non finis, les rotations nulles et les échelles invalides. Les rotations non unitaires et Z négatifs sont signalés, pas considérés automatiquement comme des erreurs. Des éléments supplémentaires sont autorisés. L'audit ne modifie aucun PLY et ne prouve pas la compatibilité du chargeur natif. Le rapport se trouve dans `validation_reports/hd-*/ply.json`.

## 2 — Test indépendant de gsplat

Ajouter `-Gsplat` à la commande précédente, LichtFeld fermé. Exécute une rasterisation et rétropropagation sur deux Gaussians. Les gradients des cinq familles de paramètres sont testés. Consigne le toolkit, nvcc, cl, Ninja et les versions. Le premier appel CUDA peut compiler une extension en cache : aucune installation de paquet, aucun changement de CUDA_HOME, du compilateur ou de PATH. Ne pas lancer de mise à niveau si le test échoue, transmettre `02-gsplat.log`.

## 3 — Pilote photométrique sur Direct GS

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "Q:\GS_Tools\Sharp2\diagnose-hd.ps1" -Job "Q:\GS_Tools\Sharp2\validation_reports\20261126-111932\reconstruction\20261126-112039-b4269d68" -RefineDirect
```

Cette commande inclut l'audit et le test gsplat. Le pilote utilise l'image RGB et la focale du cache Direct GS, une seule vue, 12 étapes Adam et une limite de 1 MP pour le rendu d'évaluation. `-Steps` et `-MaxMP` permettent de modifier ces valeurs (0 MP = résolution native, explicite). Le PLY de départ reste intact. Seuls les coefficients couleur de degré zéro sont optimisés ; position, taille, quaternion, opacité et nombre des Gaussians restent identiques. Un fichier distinct n'est écrit qu'en cas d'amélioration mesurable de la MSE sur les pixels dont l'alpha est au moins 0,95. Le pilote peut donc refuser une scène dont la couverture est trop faible. Les images before/after/target/alpha et le JSON d'évaluation sont enregistrés dans le sous-dossier `refinement` du job. La métrique n'est ni une validation de la précision métrique, ni de la qualité des vues déportées. L'optimisation de la géométrie et la densification de SHARP restent hors de ce pilote.

## Validation

42 tests CPU passent sur le conteneur Linux (y compris l'ancien test de fin de génération simulée). Les 7 nouveaux tests couvrent l'audit d'un PLY valide, la troncature, les données non finies, les quaternions nuls, les éléments PLY supplémentaires, la préservation des champs non couleur, la caméra redimensionnée et le rejet des jobs SHARP. L'API gsplat 1.5.3 a été vérifiée dans sa documentation ; aucun GPU CUDA ni PowerShell Windows ni LichtFeld n'est disponible dans le conteneur. Le test et le raffinement GPU ne sont pas validés. Les conventions couleur SHARP ne sont pas confirmées, ce pourquoi le pilote refuse ces jobs. Pas de SAM, Marigold ni de multivue dans cette livraison.
