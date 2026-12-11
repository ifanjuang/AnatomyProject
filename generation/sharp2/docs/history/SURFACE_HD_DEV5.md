# Sharp2 dev5 — Surface HD (Direct GS)

Base : archive cumulative `Sharp2-dev4-geometry-guard.zip`. Pas de changement des profils d'injection SHARP, du worker, du cache DP2, des dépendances ou de l'import sécurisé. Le mode Adaptive existant reste le défaut. Surface HD est une option expérimentale du sélecteur Sampling en mode Direct GS. Uniform reste disponible.

## Méthode

Les centres et couleurs sont exactement ceux de l'échantillonnage adaptatif existant, pour une comparaison isolant les covariances. À partir de la profondeur Z et de la focale, la dérivée de la déprojection fournit deux tangentes locales (différences centrées ou unilatérales à l'intérieur d'une surface). Les écarts-types en pixels sont déterminés par les dimensions des cellules adaptatives et réduits près des discontinuités de profondeur et des pixels invalides. La SVD des tangentes pondérées fournit les axes principaux et les échelles. Une épaisseur normale égale à 15 % du petit axe tangent maintient la covariance de rang plein. Les quaternions WXYZ représentent une rotation propre. Le calcul se fait sur CPU par blocs de 65 536 points.

Seuils de départ non calibrés sur des scènes réelles : saut de profondeur relatif de 5 %, écart-type nominal de 0,65 fois la largeur/hauteur de cellule, limitation des empreintes près des discontinuités à environ deux écarts-types, recherche bornée à environ 32 pixels de rayon. Les queues gaussiennes ne sont pas coupées. Une empreinte trop réduite peut introduire des trous. Ce n'est pas une reproduction des modèles appris PaveSplat ou SplatAnything, ni une densification des couches SHARP. Ne pas conclure à une amélioration visuelle sans comparer les rendus.

Convention de covariance et quaternions : documentation gsplat 1.5.3, https://docs.gsplat.studio/versions/1.5.3/apis/rasterization.html . SciPy est déjà présent dans le worker validé (pas de nouvelle installation).

## Installation et comparaison

Décompresser l'archive dans le dossier Sharp2 existant, LichtFeld fermé, sans relancer setup.ps1. Exécuter validate.ps1. Dans l'interface : Direct GS > Sampling > Surface HD (experimental), puis Resume si le cache DP2 est compatible. Le PLY définitif reste importable manuellement.

Comparaison indépendante de LichtFeld sur un job image terminé, avec cache DP2 scellé et source intacte :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "Q:\GS_Tools\Sharp2\compare-surface.ps1" -Job "Q:\Inputs\IMG_3555_Sharp2\20261126-140958-79b6d3c3" -Budget 2500000
```

Les deux modes utilisent le même cache, la même focale, l'échelle finale déjà enregistrée, le même budget et aucun clipping. Ils écrivent dans un nouveau sous-dossier `surface_comparisons` du job, sans écraser ses PLY. Le rapport comparison.json contient les chemins, temps, audit des PLY et statistiques de profondeur. Les deux modes doivent avoir les mêmes centres ; le rapport n'évalue pas la qualité du rendu des covariances. Importer les PLY séparément et comparer caméra source, vues latérales, contours et trous.

Le pilote `diagnose-hd.ps1 -Gsplat` reste nécessaire pour valider la compilation et les gradients GPU. Le pilote de raffinement couleur Direct GS accepte aussi le mode Surface, mais il n'a pas été testé sur GPU ici.

## Vérifications

76 tests CPU dont 9 nouveaux depuis le correctif Geometry Guard. Test de bout en bout CLI sur cache synthétique pour le nouveau mode et comparaison des deux PLY (centres identiques, cache original intact). Test synthétique 3840 x 2160 avec 300 000 points : deux modes produisant 300 000 centres, échelles et quaternions finis. Ce test n'inclut ni inférence DP2 ni rendu GPU. Temps non représentatifs de la machine cible.

Restent : validation visuelle Windows/LichtFeld, contrôle métrique post-injection, caméra commune, validation gsplat GPU, cartes SAM et Marigold, fusion et cohérence temporelle. Le correctif Geometry Guard reste actif ; le signal utilisateur d'amélioration ne remplace pas un contrôle quantitatif du nouveau résultat SHARP+DP2.
