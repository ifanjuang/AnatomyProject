# Dev14.19.1 — Surface & Normal Evidence

Base : Dev14.19 confidence pilot. Diagnostic GPU-first opt-in du Direct GS HD. La géométrie acceptée et le moteur transactionnel ne sont pas modifiés. Les clés historiques de contributions.npz (`priority`, `geometric_confidence`, `footprint_status`, etc.) sont conservées pour compatibilité, mais ne doivent pas servir de décision générale de densification : elles privilégient le modèle planaire.

## Mesures indépendantes

- `surface_input_valid` : entrées Gaussian finies, axes physiques positifs, quaternion unitaire et projection calculable.
- `sigma_camera_z_m`, `relative_axial_support`, `support_crosses_camera` : épaisseur axiale et support fini à 2 sigma pouvant atteindre le plan Z=0.
- `footprint_bound_valid` : borne de projection conservatrice contenue dans le domaine des centres de pixels. Pour l'ellipsoïde de rayon r sigma, avec r sigma_z < Z, une borne des écarts de projection est r sqrt(diag(J Sigma J^T))/(1-r sigma_z/Z). Ce n'est pas le support exact du rasterizer, ni une borne des queues gaussiennes infinies.
- `footprint_max_log_jump_bound`, `footprint_missing_bound` : majorants sur des tuiles englobant l'empreinte, via une pyramide GPU max-pooling (pas d'écrasement des extrema par moyenne). Jusqu'à quatre cellules sont lues par empreinte à un niveau choisi automatiquement. Des pixels hors ellipse peuvent contribuer à la borne ; ce n'est pas une classification certaine d'une rupture. Une pente forte peut également produire un saut relatif élevé. Les très grandes empreintes ne sont plus systématiquement exclues à neuf pixels dans ces nouvelles mesures.
- `surface_center_log_error` : écart axial au pixel le plus proche, non interpolé.
- `depth_normal`, `depth_normal_samples`, `depth_normal_dispersion` : normale centrale calculée depuis les dérivées de 1/Z en perspective ; variation angulaire sur neuf points, avec doublons de pixels supprimés. Stencil rejeté si voisin invalide ou saut relatif élevé. La dispersion 1-||moyenne des normales|| est une observation de variation, pas une courbure métrique ni un diagnostic de continuité. Moins de trois pixels distincts valides : NaN.
- `external_normal`, `external_normal_samples`, `external_normal_dispersion` : mesures analogues d'une carte externe facultative, avec orientation vers la caméra. Pas de mélange automatique des sources, pas d'interprétation de normales de matériau.
- `gs_normal` : axe de plus petite échelle seulement si celle-ci est strictement inférieure à la moitié de la seconde ; orientation vers la caméra. C'est un indice, pas une surface certifiée.
- `normal_source_angle_deg`, `gs_depth_normal_angle_deg`, `gs_external_normal_angle_deg` : angles entre les sources au centre, si les deux sont disponibles. La proximité d'une normale rasante peut rendre son signe ambigu. Les sources sont corrélées et ne doivent pas être considérées comme des mesures indépendantes probabilistes.
- `sigma_normal_m` : sqrt(n^T Sigma n), selon la normale de profondeur centrale.
- `external_normal_uncertainty` : valeur brute éventuelle de l'incertitude du modèle au centre. Pas de conversion en confiance calibrée ni d'utilisation comme poids de correction.

NaN indique une observation non disponible. Une faible erreur ou un faible écart angulaire ne garantit pas la vérité géométrique. Les mesures de normal map ne génèrent aucun relief. Le nombre d'échantillons reste borné ; les variations entre les échantillons de normales peuvent être manquées. La pyramide contrôle les extrema de profondeur, non les détails subpixelliques. Les champs sont exportés avec les IDs stables et les contributions RGB existantes.

## Normal map optionnelle

- Sans fichier, normales dérivées de la profondeur et axe de covariance disponible.
- Les nouveaux artefacts du worker Marigold `semantic/<frame>.normals.npz` comportent `normal_convention`, SHA-256 du PNG traité, modèle, révision demandée et résolution d'inférence. Ils sont détectés automatiquement. Les anciens fichiers sans convention ou digest sont ignorés (motif dans le rapport). Le cache sémantique tient déjà compte du digest du code worker.
- Une carte préparée par `sapiens_guidance.py` peut être fournie explicitement (si elle contient des normales). Aucune nouvelle inférence SAPIENS n'est installée ou lancée par cette version.
- `--hd-normal-map` avec `--hd-visibility`, ou `refine_surface.py --visibility --normal-map PATH`. Le wrapper `refine-hd.ps1 -NormalMap PATH` active automatiquement la visibilité.
- Format NPZ sans pickle : `normals` tableau float H×W×3 de vecteurs géométriques XYZ quasi unitaires, alignés exactement sur le PNG traité de la grille de profondeur ; `normal_convention` scalaire texte `camera_xyz_aligned` (X droite, Y bas, Z avant) ; `image_sha256` scalaire texte du SHA-256 du PNG traité. Optionnel : `alpha` H×W dans [0,1] (>0.8 retenu), `uncertainty` H×W float non négatif, `normal_source` texte. Les vecteurs invalides ou non unitaires sont inconnus. Le fichier explicite invalide provoque une erreur avant optimisation. Pas d'interprétation implicite d'une PNG RGB, d'axes ou de crop. Pas de rééchantillonnage automatique ; convertir les cartes externes en amont avec une transformation explicite.

## Utilisation

Sur un job existant :

```powershell
.\refine-hd.ps1 -Job "Q:\Inputs\test_Sharp2\JOB" -Visibility -NormalMap "Q:\Normals\aligned.npz"
```

Ou génération et normal map Marigold dans le pipeline existant (dépendances sémantiques déjà configurées) :

```powershell
.\run.ps1 "Q:\Inputs\test.jpg" --quality direct --formats PLY --semantic normals --hd-mode color --hd-max-mp 1 --hd-visibility
```

Le mode HD est encore limité à Direct GS et une image. L'utilisation de la profondeur est celle du cache d'origine, mise à l'échelle par le manifeste, pas une nouvelle vérité terrain. Le traitement garde l'ancien diagnostic de confiance en parallèle pour comparaison. Le score `priority` est historique et `report.json` identifie `priority_is_legacy=true`.

## Validation / limites

PyTorch commun CPU/CUDA, FP32 ou FP64. Pyramide packée et requêtes vectorisées ; pas de boucle par Gaussian. Tests synthétiques plans obliques (avec skew), courbure, désaccord des sources, épaisseur axiale, ruptures isolées, trous, grilles impaires, bornes par comparaison directe, sous-pixels, invariance de lot, provenance et intégration du worker HD avec normal map absente, explicite, automatique et ancienne non vérifiée. Le test CUDA est conditionnel. Pas de validation CUDA/Windows, ni de benchmark réel UHD. Pas de voisinage anisotrope GPU, de fusion des normales multi-bandes, de normal integration, de subdivision ni de transport piloté par ces mesures. Le GaussianStore demeure CPU autoritatif. Aucun changement de dépendances.
