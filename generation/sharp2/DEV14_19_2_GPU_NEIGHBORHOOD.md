# Dev14.19.2 — GPU anisotropic neighborhood pilot

Base: Dev14.19.1. Port partiel du voisinage anisotrope CPU `overlap_neighborhood.py` vers PyTorch. Diagnostic intégré au Direct GS HD `--hd-visibility`, sans modification de géométrie ni nouvelle dépendance. Le GaussianStore CPU reste autoritatif.

## Recherche et contrat

- Sélection maximale de 4096 requêtes parmi les Gaussians contribuant au rendu dans le masque. Moitié par résidu total, moitié par résidu par unité de masse (plancher 1e-6), sans doublons ; tous les Gaussians restent candidats voisins, y compris les occultés. Les autres requêtes sont explicitement non évaluées. Ce choix est un pilote photographique, pas une politique finale de raffinement ni une couverture uniforme de toute la scène.
- Classes de taille log2 du plus grand axe physique. Pour chaque paire de classes requête/candidat, une grille spatiale creuse utilise des cellules de largeur `1.001 * r * hypot(smax_query, smax_target)`. Le critère `d^T (C_i+C_j)^-1 d <= r²` implique la borne euclidienne `||d|| <= r sqrt(lambda_max(C_i)+lambda_max(C_j))`. Une requête inspecte sa cellule et les 26 voisines. Les collisions de hash sont filtrées par les coordonnées exactes. Pas de matrice NxN, ni de top-K avant filtrage. Ce critère est une proximité anisotrope, non la mesure exacte de l'intersection de deux ellipsoïdes ou de leur contribution raster.
- Indexation en FP64 et clés int64. Phase étroite FP64 sur les seules paires présélectionnées, quaternions renormalisés, covariance combinée mise à l'échelle, Cholesky et résolution triangulaire. Refus des systèmes mal conditionnés par borne conservative sur la plus petite valeur propre (1e-12 normalisé). Le calcul en FP64 constitue un compromis de robustesse à profiler sur RTX 4090, pas une optimisation finale.
- Budget par requête: 4096 candidats de phase large, y compris soi-même et collisions. Lots de 64 requêtes. Maximum configurable `batch * max_candidates <= 524288`. Les résultats d'une recherche incomplète (budget dépassé, domaine d'indexation trop grand, géométrie invalide, système mal conditionné) sont inconnus, jamais interprétés comme une absence de voisin. Les statistiques partielles ne sont pas publiées comme mesures complètes. Le comptage broad est un compteur de travail estimé, pas un nombre de voisins distincts.
- Pas de réduction topologique, de déplacement, de fusion ou de subdivision. Le score de priorité historique reste inchangé. Pas de sélection sur une confiance scalaire.

## Normal maps et couches

Trois canaux séparés: axe de covariance GS, normale dérivée de profondeur, normale externe alignée. Pour chaque paire satisfaisant le critère de proximité, compter les normales disponibles et celles dont l'angle axial non orienté est <=30 degrés; pour ces dernières, mesurer la moyenne des distances absolues entre centres projetées sur les deux normales, en mètres. L'angle utilise `abs(dot)` car l'axe de covariance est non orienté. Deux couches parallèles peuvent s'accorder en angle tout en étant séparées. La séparation est donc une observation supplémentaire, pas un classificateur de couche ni de surface.

Les normales de carte sont associées à un Gaussian uniquement si sa masse visible est positive, la borne d'empreinte est valide, l'erreur centrale log-Z <=0.03 et le support axial relatif <=0.1. Cette règle expérimentale évite certaines associations aux couches cachées mais ne prouve pas une appartenance à la première surface. Elle n'exclut aucun voisin de la recherche 3D; elle limite seulement les comparaisons de normales de carte. L'incertitude du modèle et la dispersion sont conservées dans les champs Dev14.19.1, pas converties en poids probabilistes. Sans carte externe, son nombre d'observations est zéro si la recherche est complète.

## Champs contributions.npz (ordre des IDs stable)

- `neighborhood_queried`, `neighborhood_complete`, `neighborhood_map_normal_eligible` : booléens indépendants.
- `neighborhood_broad_count`, `neighborhood_overlap_count`, `neighborhood_min_pooled_distance` : compteur de phase large, nombre de voisins satisfaisant le critère, distance de Mahalanobis minimale sans dimension.
- `neighborhood_normal_observed_count`, `neighborhood_normal_compatible_count`, `neighborhood_mean_normal_separation` : canal axe GS.
- `neighborhood_depth_normal_*`, `neighborhood_depth_mean_normal_separation` : canal profondeur.
- `neighborhood_external_normal_*`, `neighborhood_external_mean_normal_separation` : canal externe.
- Pour une recherche incomplète/non demandée: -1 pour les comptes de voisins, NaN pour distances. Pas de normale compatible: séparation NaN. Le JSON HD rapporte le nombre de requêtes et de recherches complètes.

## Validation

CPU : comparaison des nombres de voisins avec le KD-tree SciPy existant sur un nuage anisotrope aléatoire; voisin de grande taille loin d'une petite requête; normales opposées, couches parallèles, données de carte manquantes ou divergentes; budget insuffisant; conditionnement extrême; invariance de taille de lot; sélection équilibrée; intégration HD avec rasterizer simulé. Test conditionnel CPU/CUDA ajouté, non exécuté dans l'environnement sans CUDA. La somme FP32 des séparations peut varier légèrement selon l'ordre d'accumulation GPU. Les résultats proche du seuil restent sensibles aux arrondis. Aucun benchmark réel UHD ou VRAM, ni validation Windows/CUDA.

Prochaines étapes: tests sur vrais nuages SHARP, mesure du taux de complétude, budget spatial adaptatif (incluant régions à forte courbure et faibles résidus), comparaison alternative BVH/grille multi-échelle persistante et FP32 sélectif, mesures de continuité et de provenance de couches, consensus multi-source, puis politiques transactionnelles. L'index de cette version est reconstruit par paire de classes et n'est pas encore un index persistant. Les tris, synchronisations par lots et distributions de tailles très larges peuvent devenir coûteux. Ne pas traiter les voisins de proximité comme des connexions de surface certifiées.
