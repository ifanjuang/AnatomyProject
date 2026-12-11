# Reconstruction multi-source — première génération directe native

## Décision

Le moteur n'est pas subordonné à SHARP. Quatre familles de candidats, avec sélection explicite et non une hiérarchie universelle :

- SHARP Native : GS natives immuables, apparence et couverture, géométrie à qualifier.
- SAPIENS Native : XYZ FP32 préservés (forme humaine candidate), RGB source et tangentes locales.
- DP2 Native : Z caméra et K scellé (scène générale ou sujet), RGB source.
- Adaptive Hybrid : futur graphe de candidats alignés, choix par région, couche, fréquence, visibilité et incertitude. Aucun mode automatique ni fusion arbitraire des profondeurs n'est activé.

MoGe reste candidat après audit de son contrat. Les modèles anatomiques sont des contraintes/priors séparés de la géométrie observée. Le R0 SHARP n'est pas une vérité métrique ni un préalable lorsqu'une autre source suffit. Pour une scène avec humain et environnement, garder les supports distincts, préserver les frontières et les occultations. Un désaccord entre fournisseurs est une incertitude, pas une preuve de défaut du fournisseur minoritaire.

## Code présent

`generation/sharp2/direct_xyz.py` extrait le noyau de surfels du comparateur orthographique V3.2 sans introduire un deuxième moteur. `build_xyz` conserve les centres XYZ natifs exportés en FP32 ; K borne uniquement les empreintes, sans reprojection ni alignement. `build_depth` convertit Z caméra avec K explicite et le même noyau. Masque alpha > .8, voisinages valides et continus, SVD tangentielle, covariance positive, épaisseur fine, couleur RGB source. Budget de grille échantillonnée explicite. Le comparateur historique appelle désormais cette API. Quatre configurations synthétiques avec/ sans K, stride 1/2 : tous les champs identiques au noyau V3.2 d'origine. Le chemin de production `direct_gs.py`, `direct_anatomy.build`, et les politiques de transport ne sont pas modifiés.

`qualify_native_surfaces.py` exporte des PLY 3DGS SH0 sRGB avec log-scales, logits d'opacité, quaternions WXYZ, plus UV des pixels et normales géométriques. À partir des rapports 9E existants : SAPIENS seul, DP2 seul (masque scellé ou mode scène explicite), ou les deux. Aucun chargement de PLY SHARP, aucun alignement ou nouvelle inférence. Les contextes HD doivent déjà exister ; la préparation depuis une photo sans ancien job reste à découpler. Les deux exports matched conservent les mêmes UV retenus, pas une géométrie, caméra ou empreinte identique. Ne jamais superposer ces PLY dans des frames natifs non enregistrés. `report.json` scelle les entrées et sorties. Aucun changement de données source ni de F_ready.

## Utilisation avec les résultats existants (PowerShell)

Depuis la racine du moteur (nouveau monorepo ou checkout avec les modules de génération directe) et dans un environnement existant NumPy/SciPy/Pillow compatible. Le worker GPU n'est pas nécessaire pour cet export CPU.

```powershell
# $point et $dp2 = chemins complets des batch-report.json déjà calculés
# $case = clé exacte commune dans leurs objets cases
# $outputRoot = répertoire de résultats hors Git
$stamp = Get-Date -Format yyyyMMdd-HHmmss-fff
python .\qualify_native_surfaces.py --case $case --point-report $point --dp2-report $dp2 --stride 2 --output "$outputRoot\native-$stamp"
```

SAPIENS seul : omettre --dp2-report. DP2 sujet seul : --dp2-report et --mask-report (même contexte), omettre --point-report. DP2 scène : --dp2-report --scene. Le programme refuse un répertoire existant et n'effectue aucune nouvelle inference. Si le raster échantillonné dépasse le budget, choisir un stride explicitement ; ne pas réduire silencieusement la résolution. Les paramètres de densification actuels conçus pour une surface sur les rayons de K ne doivent pas être appliqués aux XYZ natifs hors rayons sans adaptation.

## Suite

1. Sur les cas 9E existants, B0 SAPIENS et D0 DP2 directs : sorties indépendantes et mêmes UV retenus. Évaluer couverture, discontinuités, géométrie locale, silhouette et fidélité photo dans chaque caméra candidate. Réutiliser le comparateur ortho et le protocole de caméra de [9E_CAMERA_AND_MULTISOURCE.md](9E_CAMERA_AND_MULTISOURCE.md).
2. Comparaison GPU contrôlée des mêmes supports, échelle d'affichage, raster et éclairage ; mêmes conventions de couleur/opacité ; isoler le sujet SHARP dans un diagnostic distinct. La sélection par pixel doit tenir compte des différentes empreintes et de l'occlusion. Native SHARP n'est pas un surfel sur chaque pixel : ne pas comparer son nombre de splats comme un score.
3. Adapter `adaptive_direct`, `structure_direct`, `direct_color` et leurs gates aux centres XYZ natifs : subdiviser sur des observations valides, conserver couches/provenance, optimiser les couleurs et opacités par rendu avant tout déplacement des centres. Pas de remplissage automatique des trous.
4. Qualifier la fusion par fréquence sur des repères communs (SAPIENS/DP2/MoGe/SHARP/normal/anatomie), puis choisir transport ou création de GS et non une correction forcée de SHARP. Contrôler Jacobien, covariance, épaisseur, inversions et résidus par région. Comparer à chaque candidat natif ainsi qu'à la version précédente. Garder les zones inconnues/conflit distinctes.
5. Intégrer à 9F la provenance multi-source et les identités/cellules canoniques documentées dans le plan de convergence, sans imposer une source unique. Ce PR n'intègre pas le code 9F.

## Validation

Tests locaux sur le snapshot 9E importé : 27 réussis, dont 5 nouveaux (XYZ hors rayon préservés, K DP2, échelle, ruptures, masques, quaternions, budget, PLY et entrée scellée, export sans job SHARP). Régression comparateur synthétique : quatre configurations, tous champs identiques. CI CPU ciblée séparée. Aucun test GPU ou nouvelle photo réelle dans cette PR, aucune qualification anatomique, métrique ou multivue. Le choix morphologique automatique et le mode hybride restent à développer. La pré-release 9E précédente n'est pas déplacée.
