# Native surface audit — 9E

Comparaison en lecture seule des quatre PLY du rapport `sharp2.native_surface_candidates/1`. Reprend les fichiers existants, pas de réexport ni d'inférence. Vérifie les SHA, les encodages PLY, la normalité des quaternions, les UV et l'identité exacte des sous-ensembles matched. Mesure les empreintes projetées avant filtrage raster, les rapports d'épaisseur et d'anisotropie, les angles de normales et résidus de corde normalisés sur voisins continus. Les statistiques sont des diagnostics de représentation et de rugosité, pas une mesure de résolution indépendante ni d'exactitude anatomique. Les caméras des fournisseurs restent des hypothèses.

```powershell
& $worker -u "$repo\tools\9e\compare_native_surfaces.py" --native-report "$native\report.json" --alignment-report "$alignment\alignment-report.json" --render --output "$suite\native-audit-$stamp"
```

Sans --render : CPU seulement ; l'alignement est facultatif. Avec --render : sept angles ortho, RGB/gris/alpha, comparaisons native et matched séparées, même cadrage robuste dérivé des centres DP2 et même shader de diagnostic. Le report d'alignement doit correspondre aux mêmes batches et artefacts. On réutilise explicitement la translation et l'échelle uniforme existantes pour la caméra d'affichage, même si le gate projectif n'est pas passé (signalé dans le rapport). Ce n'est pas une adoption de la transformation ni un recalage anatomique. Pas de reprojection B2. Le cadrage diffère éventuellement du V3.2 original qui utilisait la grille DP2 complète. Pas de comparaison pixel à pixel de vues synthétiques non enregistrées. Les mesures CPU sont calculées dans les repères natifs.

## Suite de la représentation

1. Vérifier ce rendu sur les exports 9E réels, comparer ensuite à SHARP R0 avec mêmes conditions de rendu et masque distinct ; le comparateur actuel porte seulement sur les deux familles surfaciques. Ne pas traiter les normales estimées des GS SHARP comme normales mesurées.
2. Séparer résolution du réseau, raster HD, densité GS et résolution d'affichage. Normalisation multiscale du voisinage, PCA robuste et test de plan/quadrique à centres fixes, frontières et validité ; conserver différences finies comme référence. Intégrer au travail Surface Analysis, pas un deuxième atlas.
3. Évaluer covariance tangentielle, épaisseur et empreinte projetée ; comparer filtrage classique/antialiased avec gsplat existant. Ne pas augmenter l'épaisseur pour cacher les conflits. Mip-Splatting (https://github.com/autonomousvision/mip-splatting) et 2DGS (https://github.com/hbb1/2d-gaussian-splatting) restent des références à auditer avant adoption.
4. Réutiliser direct_color.solve pour couleur à géométrie/opacité fixes. Ablations distinctes empreinte, opacité, couleur et orientation ; gate régional et rollback. Puis subdivision adaptative native XYZ, preuves de fréquence et couverture. Optimiser la fidélité à densité raisonnable, pas un nombre prédéterminé de GS.
5. Fusion multifréquence après qualification de caméra et repère commun ; conserver les sources, conflits, couches et provenance. Pas de 9F dans cette PR.
