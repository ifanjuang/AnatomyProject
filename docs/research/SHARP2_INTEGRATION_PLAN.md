# Sharp2 — plan de convergence des recherches et du socle Surface Analysis

**Décision proposée le 11 décembre 2026. Documentation seulement.** Référence inspectée : AnatomyProject `2c2d9bf2f4c6d100a02da8cff6401c491ee7a66d` (9E experimental baseline, PR #4). Le dépôt est public; StableSplat reste la référence privée historique. Les sources 9F.0–9F.7 ne sont pas republiées à cette étape. Les documents originaux et leurs sources restent conservés à une révision immuable, référencée dans [la provenance](SHARP2_RESEARCH_PROVENANCE.json).

## 1. Point d'entrée unique et hiérarchie des décisions

- [AGENTS.md](../../AGENTS.md) : arbre unique, licences, confidentialité, règles de qualification.
- [Architecture](../ARCHITECTURE.md), [roadmap](../../ROADMAP.md), [dépendances](../../dependencies/sources.json) : conventions et phases officielles.
- [Qualification 9E](../9E_GEOMETRY_HANDOFF.md), [évidence](../9E_GEOMETRY_EVIDENCE.json), [historique facial](../../generation/sharp2/FACIAL-FIDELITY-QUALIFICATION.md), [atlas](../../generation/sharp2/FIDELITY-ATLAS-ROADMAP.md) : sources primaires du travail déjà intégré; conserver T1–T5 et F_ready=false.
- [Registre des recherches](SHARP2_RESEARCH_AND_DECISIONS.md) : les méthodes, les raisons de retenir, différer ou rejeter, les ambiguïtés et les ablations proposées (pas une sélection finale de dépendances).
- [Dossier de reprise Surface Analysis](SHARP2_SURFACE_ANALYSIS_HANDOFF.md) : algorithmes, tests, contrats du prototype, spécifications suivantes et limites.
- [Provenance](SHARP2_RESEARCH_PROVENANCE.json) : empreintes de l'archive et de ses fichiers. Aucun code privé, sortie réelle ou poids dans cette PR.

La roadmap officielle et les contrats natifs prévalent en cas de divergence. Les références scientifiques sont des pistes à revalider; les résultats rapportés ne valent pas exécution locale. Ne pas supprimer une méthode écartée sans conserver motif et conditions de réexamen. Les numéros de phase historiques sont des clés de recherche, pas des branches de production.

## 2. Correspondance explicite des deux roadmaps

Révision du 11 décembre 2026 : 9F est le chantier de fidélité monoculaire HD (RGB, normales, résolution et analyse), 9G personnalise l'anatomie, 9H construit les atlas, puis 9I fusionne les observations. Les données UV0 et les identités de cellules doivent être préparées dès 9F ; l'UV2 final peut être révisé après fusion avec mapping et provenance. Voir [roadmap officielle](../../ROADMAP.md).

| Branche R&D historique | Phase officielle AnatomyProject | Apport à conserver |
|---|---|---|
| 9E | 9E T1–T5 | Calibration, normalisation, transport et binding mono/multifaces. Ne pas rouvrir ni remplacer ses algorithmes validés. |
| 9F.0–9F.2 | 9F socle Surface Analysis | Classification optique/visibilité, poids par rayon, atlas surfacique métrique. |
| 9F.3–9F.5 | 9F socle; préparation 9H et 9J–9K | Empreintes UV, consensus, plan de complétion **diagnostique** seulement. |
| 9F.6–9F.7 | 9F socle | Identité persistante, hiérarchie et voisinage anatomique. |
| 9F.8–9F.11 (prévu) | 9F socle, puis 9H | Résolution effective, épaisseur, atlas par blocs, raffinement, non-régression. |
| 9G historique | 9G | Anatomie canonique personnalisée, pose/expression et correspondances. |
| 9H historique | 9I | Fusion multiphoto après construction du référentiel atlas. |
| 9I historique | 9H puis 9J | UV0/UV1/UV2, atlas HD, UDIM ; complétion/matériaux ensuite. |
| 9J historique | 9J puis 9K | Support plausible des surfaces inconnues, puis densification et nouveaux GS, provenance distincte. |
| 9K historique | 9L | Fusion seamless, optimisation fréquentielle et transaction. |
| 9L historique | 9M | Qualification, export Baker/UE/VR/physique. |
| 10A–E historique | Suite de la roadmap à arbitrer | Apprentissage individuel progressif, expressions, poses, matériaux, mises à jour. |

La complétion d'une surface non observée n'est pas la même opération que la densification d'une surface réellement observée à faible couverture; les deux conservent leurs statuts, contrats et critères.

## 3. Réconciliation avec les modules réellement présents

Inventaire des noms et signatures inspectés; la réutilisation proposée n'est pas encore implémentée ni une certification de compatibilité. À chaque PR, relire les corps des fonctions, tests et historiques actuels; ne pas créer un doublon fonctionnel. Un sous-module fonctionnel de type `generation/sharp2/surface_analysis/` est une possibilité, pas un chemin obligatoire. Conserver les imports locaux historiques et les contrats.

| Fonction du prototype / idée | Code AnatomyProject à inspecter et réutiliser | Delta original à porter |
|---|---|---|
| `sharp2_coverage_ref.py`, `ray_replay.py` | `contribution_weights.attribute`, `RasterBackend.prepare_sparse_colors`, `SparseColorRaster`, `native_visibility`, `resident_raster` | Poids par rayon et ordre, masse manquante, quantiles conditionnels, compatibilité anatomique, classes de couverture. Référence CPU de test, pas second raster GPU. |
| `surface_identity.py`, `surface_hierarchy.py` | `canonical_topology.match`, `canonical_transport`, `multiface_support.PatchOracle`, `canonical_uv_reference.evaluate` | Adresse persistante de cellule (topologie/face/chemin); révisions indépendantes; quadrature et voisinage adaptatifs, barrières et budget. Ne pas redéfinir les supports 9E. |
| `surface_atlas.py`, `footprint.py`, `uv_sparse.py` | `surface_footprint.footprints`, `photo_uv`, `observed_uv_bake.bake`, `multiview_uv.accumulate`, `mhr_evidence` | Aire métrique et découpage, échantillonnage adaptatif, preuves par cellule/capture, atlas diagnostic sparse puis UV2 haute résolution. |
| `depth_consensus.py` | `cross_source`, `surface_evidence`, `pointmap_validation`, `real_view_fusion.classify_metric/select`, `geometry_evidence` | Incertitude et conflits par couche/cellule et groupe indépendant, distributions de profondeur; ne pas confondre rayons synthétiques et photos réelles. |
| `completion_plan.py` | `contextual_density`, `adaptive_split`, `subject_density_guard`, `regional_proposal`, `synthetic_completion` | Politique conservatrice : déficit observé, non observé, conflit, budget non résolu, ancrage local. Aucune mutation. |
| `quality_gate.py` | `refine_quality_gate.compare/run_validated`, `render_metrics`, `transaction_core`, `transaction_runner`, `GaussianStore` | Non-régression régionale cumulative contre SHARP/R0 et dernière version acceptée; blocage si preuves manquantes; modifications uniquement via transactions. |
| Identity, pose, expression et fusion photo | `shared_identity.read_view/candidates/replay/run`, `shared_geometry`, `facial_registration`, `multiview_pipeline`, `multiview_graph`, `metric_pose_graph` | Séparation facteurs permanents/variables, observations persistantes multi-échelles et holdouts. Ne pas recréer le graphe ni l'inférence MHR. |
| Matériaux, export, rig et physique | `vr_asset`, `contracts/asset-v1.schema.json`, `ue_exchange/`, Baker `observed_geometry`, `geometry_alignment`, `surface_fusion`, `scale_lock`, `appearance_pack` | Définir la frontière : Sharp2 fournit evidence/GS/atlas; Baker prépare proxies, bindings et propriétés physiques; Unreal consomme un contrat versionné sans réinférence par défaut. |

## 4. Contrats à ne pas perdre lors du portage

**UV0** : source photo immuable, K, taille, orientation, crop/resize, convention de pixel; aucune couleur générée. **UV1** : modèle canonique, faces/corners, charts et barycentriques qualifiés, topologie et révision. **UV2** : atlas dérivé du sujet, mapping réversible UV1→UV2, tuiles/UDIM, résolution et provenance. UV0 peut être une famille de projections par capture, pas une seule texture. Le prototype historique UV0/UV1 ne doit jamais écraser cette convention plus riche.

Adresse stable : namespace de sujet explicitement fourni (local), topologie et face stable, chemin hiérarchique. Révisions distinctes géométrie, UV1, atlas UV2, caméra/source UV0 et observations. Changement de géométrie invalide les preuves à revoir sans changer l'adresse; changement de topologie exige correspondance validée. Révision d'atlas seule ne change pas identité. Ne jamais supposer que les IDs de `asset-v1` persistent entre publications; rattachement `(asset_id, id)`, `source_row`, filiation parent/enfant dans futur contrat versionné et mapping packed-to-source séparé. Une association multifaces n'est pas une fusion de vues.

Conserver les conventions RDF et valeurs de PLY documentées (log-scales, logits opacité, quaternion WXYZ, SH0 sRGB; optimisation en RGB linéaire). Activer chaque paramètre une seule fois, ne pas appliquer un deuxième changement d'axes/gamma, distinguer camera-z et distance le long du rayon, matrice covariance et dimensions. Échelle non qualifiée = unités natives; les métrages ne deviennent pas des mesures par convention. Garder `sharp2.canonical_binding/2` et compact/source-row; ne jamais traiter la sortie mixte comme canonique. Les normales Ngeom/Nsapiens/Nphys/Ndetail et le modèle d'éclairage sont distincts.

Quatre cartes séparées : optique (alpha composité et poids), géométrie (support, distance, covariance, incertitude), photographie (pixels utiles par direction, angle, netteté et visibilité), fréquence (détail réellement reproduit). Ne pas réduire à un score unique avant décision; éviter les conflits géométriques masqués par le rendu. Lors de la génération future : observed/inferred/generated conservés en géométrie **et** apparence, atlas et GS. Aucun modèle génératif n'est une preuve indépendante.

## 5. Ordre de travail et portes de validation

### Préparation de la convergence à partir du socle du 14 décembre 2026

L'objectif 9F est d'établir **où le détail source HD est effectivement préservé**, avec une preuve par région et par capture. La campagne documentée par la [PR #12](https://github.com/ifanjuang/AnatomyProject/pull/12) fournit les premiers candidats natifs. Retenir **un candidat N0, une capture et un contexte HD scellé par exécution**. Le pilote SAPIENS XYZ FP32 permet d'étudier le cas hors rayons de la caméra de référence. DP2 N0 permet un essai séparé avec Z et K scellés. N1 SAPIENS reste une variante d'orientation pour l'ablation.

| Entrée de la première intégration UV0 | Réutilisation et contrôle |
|---|---|
| Contexte `sharp2.hd_context/1` et RGB | `hd_context.load` vérifie le raster HD et son empreinte. Conserver les tailles native, traitée et HD, l'empreinte du RGB rectifié natif et les transformations de pixels. Réutiliser `camera_contract.resize_crop` et `photo_uv` pour les transformations explicites. Une couleur échantillonnée dans le RGB HD reste associée à ce raster. |
| Un candidat du rapport `sharp2.native_surface_candidates/1` | Réutiliser les contrôles d'intégrité et d'ordre des lignes de `compare_native_surfaces.load_candidate` sur le PLY et `samples.npz`. Vérifier le contexte par les empreintes des entrées. Conserver la ligne PLY et le pixel entier `(x, y)` du raster HD. L'identifiant de ligne est local à l'empreinte du PLY. Le pixel échantillonné et le centre reprojeté sont deux mesures distinctes pour le XYZ natif. |
| Caméra et empreintes | Conserver K de référence et K du fournisseur selon leur provenance. Pour un K explicite, réutiliser `camera_contract.projection_jacobian` et les mesures de sigma projeté de l'audit natif. Rapporter les empreintes en pixels du raster et la résolution du réseau séparément. Si le K fournisseur est indisponible, laisser ses empreintes projetées indisponibles. |
| Normales directes facultatives | Rattacher chaque rapport `normals` à la même empreinte RGB et au même raster via `sealed_npz` et `normal_input.load_aligned_normals`. Comparer les modèles et les variantes géométriques sur l'intersection des pixels valides. Distinguer accord des plans (non signé) et orientation sous un repère documenté. Conserver Ngeom et Nsapiens dans des champs distincts. L'usage comme Ndetail attend la qualification des axes et du signe. |

#### Premier diagnostic UV0

`generation/sharp2/inspect_uv0.py` accepte un rapport d'export natif 9E et un candidat `sapiens_native` ou `dp2_native`. Réutiliser l'arborescence des artefacts scellés avec leurs chemins d'origine. Le diagnostic utilise NumPy, SciPy et Pillow sur CPU.

```powershell
python .\generation\sharp2\inspect_uv0.py --native-report $nativeReport --candidate sapiens_native --output $outputSapiens
python .\generation\sharp2\inspect_uv0.py --native-report $nativeReport --candidate dp2_native --output $outputDp2
```

- `report.json` (`sharp2.uv0_observations/1`) identifie la capture et la variante, scelle les fichiers, compte les pixels retenus dans le raster HD et distingue les tailles du RGB natif, du raster traité, de l'inférence connue et du raster HD. Une position hors de la grille du stride et une position échantillonnable sans ligne PLY sont comptées séparément.
- `observations.npz` contient `source_row` (ligne zéro-indexée de ce PLY), `uv` (centre entier `x,y` dans le raster de travail), `uv0` (origine en haut à gauche, `(uv + 0.5) / [largeur, hauteur]`) et `rgb` (octets sRGB lus dans le RGB HD scellé). Le RGB natif rectifié reste référencé par son empreinte lorsqu'elle est renseignée dans le contexte.
- Lorsque le candidat déclare K, `projected_xy_px` et `projected_sigma_px` décrivent le centre reprojeté et les deux demi-axes d'un écart type de la covariance projetée, en pixels, avant filtrage du raster. Le rapport sépare le K de référence et le K utilisé. Une mesure de projection indisponible est représentée par `null` dans le rapport. La visibilité indépendante, la couverture optique et le détail fréquentiel restent à mesurer.
- Les critères CPU couvrent le RGB de chaque ligne à sa coordonnée, la préservation des centres SAPIENS hors rayons, la reprojection DP2 sur le raster scellé, la justesse de l'empreinte sur un cas analytique et le rejet d'un sceau ou d'une correspondance invalide. Chaque exécution écrit dans un dossier neuf hors des sources. Seul un manifeste complet scelle la sortie. Les indicateurs `metric_validated`, `independent_view_validated`, `geometry_published` et `F_ready` valent `false`.

La suite Sharp2 sur Linux CPU a donné **1 059 réussites et 28 tests ignorés**, dont dix nouveaux tests UV0 réussis. La commande complète a également été vérifiée sur un raster synthétique de 768 × 1344, avec 1 026 342 lignes scellées produites en 6,75 s et un pic de mémoire du processus d'environ 799 Mio sur cette instance. Le pilote réel reste à vérifier avec les artefacts 9E.

Le pilote Direct GS sur une photo dispose d'une entrée CPU dédiée. Fournir un job terminé en `--quality direct --sampling surface` et garder ensemble son `animation.json`, son `metric_local.json` et les fichiers scellés dans `cache`, `PLY` et `metric_artifacts`.

```powershell
python .\generation\sharp2\inspect_uv0.py --direct-job $surfaceJob --output $outputDirectUV0 --preview-maps
```

Le rapport `sharp2.direct_uv0_observations/1` garde l'ordre original des lignes du PLY. Le contrôle lie chaque centre au pixel traité, vérifie sa profondeur et sa couleur, puis ramène le pixel à la photo pleine résolution par la transformation demi-pixel. Dans `observations.npz`, `uv` et `rgb` identifient le pixel et la couleur de la grille traitée. `native_xy_px` indique sa position dans la photo pleine résolution et `native_rgb_nearest` conserve le pixel pleine résolution le plus proche. Cette différence de couleur sert à choisir des zones à inspecter. La mesure de fidélité passe par les rendus comparés à la même caméra. Les options de qualification restent désactivées et l'UV0 peut servir de provenance pour un futur rattachement 9G.

L'option `--preview-maps` écrit une planche `preview.png`, la couverture des pixels échantillonnés (`support.png`), les deux relevés RGB sur la même grille et leur écart absolu moyen sur les trois canaux (`rgb_difference.png`, échelle 0–255). Le masque de couverture identifie les mesures disponibles. Les cartes suivent le raster traité et restent clairsemées entre les échantillons, en préparation du travail d'atlas.

`compare_direct_photo.py` compare les variantes `surface` et `surface-native` issues du même cache. Définir les centres de gros plan avec `--region nom u v`. Les coordonnées sont comprises entre 0 et 1 depuis le coin supérieur gauche de la photo. `--size` est la dimension du carré en pixels natifs. Le worker GPU utilise une caméra recadrée commune pour chaque paire. La planche `details.png` affiche la photo et les deux rendus. La planche `uv0.png` met la photo et sa couverture UV0 à plat. Les scores du rapport utilisent le même masque de référence pour les deux variantes. Ils décrivent la fidélité au point de vue source.

`pilot_color_batch.py` applique le raffinement `color` existant à des photos indépendantes. Le lot produit une planche photo/référence/résultat et un rapport avec un résultat par photo. Pour un PLY accepté, les champs autres que les trois coefficients RGB sont vérifiés octet par octet. La comparaison emploie le même masque de référence avant et après. `--reuse-surface` peut réutiliser le job existant de la première photo en copiant ses artefacts dans le lot. Un rejet conserve la référence dans l'aperçu. Une erreur sur une photo reste dans le rapport et le lot poursuit les autres photos. Le PLY produit porte ses couleurs par splat. Le chemin expérimenté pour une texture échantillonnée au rendu reste le PLY associé au sidecar SPTEX001, avec UV0 et un lecteur compatible.

`pilot_sptx.py` prépare une première comparaison SPTEX sur un cas dont la couleur a été acceptée. Choisir avec `--center U V` un point à l'intérieur de la zone du sujet, en coordonnées normalisées depuis le coin supérieur gauche de la photo. Le CPU sélectionne les splats dont l'empreinte reste dans la zone de support, puis exporte et relit le paquet `runtime/surface.ply` + `runtime/texture.sptx`. `photo_crop.png` documente la fenêtre choisie. `preview.png` montre les mêmes lignes à 0° et 15° avec la couleur du PLY, l'échantillonnage projectif et son approximation affine. Le rapport compte les échantillons valides et les écarts à la photo à 0°. Cette comparaison qualifie le comportement du lecteur CPU sur la zone testée. L'intégration UE, le maillage anatomique et son UV1 ont leurs propres étapes de qualification.

Le lecteur CPU rend le recadrage à la résolution demandée par tuiles. Il écarte d'une tuile les splats dont le rectangle tangent projeté ne peut pas la toucher. Le test compare les pixels RGB et les comptages au rendu en une passe à 0° et à 15°, avec une tolérance de 10⁻⁶ pour l'alpha flottant. Pour un futur lecteur GPU, comparer le rendu projectif, l'approximation affine, l'alpha et les échantillons rejetés sur le même paquet. Une couleur par splat dans le chemin gsplat sert de référence pour cette comparaison.

La planche affiche les pixels rendus à leur taille réelle. `--size 192 --render-size 384` garde la même fenêtre de 192 pixels dans la photo et trace un rendu de 384 pixels par côté avec la caméra redimensionnée. Cette option affine l'affichage du zoom à partir des mêmes données photo et du même paquet SPTEX.

Les PNG `yaw_00_*` et `yaw_15_*` exposent les rendus RGB par splat et SPTEX projectif à leur taille réelle. La carte `texture_share` indique la fraction de l'alpha composité fournie par des lectures valides de la texture, sur une échelle linéaire de 0 à 255. Le rapport donne aussi la proportion d'alpha texturé sur l'image et le nombre de pixels opaques où la texture apporte au moins 90 % de l'alpha. Ce contrôle mesure la disponibilité de la texture depuis chaque angle, avec la couleur du PLY comme repli.

`compare_full_photo_texture.py` rend le cadre entier depuis la caméra source à un grand côté spécifié par `--long-edge`, avec le même PLY et la même opacité. Sur un rayon de cette caméra, la coordonnée photo est commune aux points traversés. Le comparatif GPU applique le RGB de la photo aux pixels opaques où la profondeur moyenne et sa dispersion sont compatibles avec la profondeur source. Les autres pixels gardent leur RGB par splat. Les deux PNG et la carte de support sont exportés à leur pleine résolution. Cette projection en vue source sert de contrôle avant la qualification d'un lecteur SPTEX GPU par intersection et depuis d'autres angles.

#### Suite de la qualification

1. **Pilote réel.** Produire un rapport par candidat sur les artefacts 9E existants. Examiner silhouette, visage et plis sur leurs pixels d'origine. Vérifier le nombre de lignes scellées, les tailles de raster, les pixels non documentés et les empreintes proches des frontières. Conserver les hypothèses de caméra propres à chaque candidat.
2. **Attribution de la fidélité HD.** Sur un candidat, comparer deux rendus de la même capture à centres, support, caméra, masque, éclairage et résolution de sortie fixes. Faire varier un seul paramètre, par exemple la taille des empreintes à orientation, couleur et opacité constantes. Examiner l'alpha, les résidus RGB et les écarts par bande de fréquence sur les mêmes pixels valides. Une amélioration doit être localisable dans le RGB source et reproductible avec le même protocole. Les zones occultées ou incertaines restent inconnues.
3. **Extension du support.** Brancher les contributions natives par rayon et les normales directes séparées après leurs contrôles de repère et de signe. Faire passer les comparaisons régionales contre N0 et la dernière variante acceptée avant toute décision de raffinement.

#### Première vérification géométrique multiphoto

Sur des photos d'un même sujet dans une même pose, utiliser le manifeste métrique existant avec les PLY en repère caméra, les profondeurs caméra-Z, les intrinsics, les poses caméra-vers-monde et les empreintes des fichiers. Les poses et l'échelle doivent être qualifiées en amont. Le diagnostic exige des photos et des centres caméra distincts.

1. **Choisir une zone avant le traitement.** Retenir une petite surface partiellement cachée dans la vue de référence et visible dans deux vues supplémentaires. Garder la même pose et le même éclairage. Si possible, garder une quatrième vue hors du manifeste pour la comparaison finale.
2. **Contrôler les entrées.** Pour chaque vue, conserver le PLY dans le repère de sa caméra, la photo sur la grille rectifiée à laquelle correspond K, et la profondeur caméra-Z en mètres au format `.npy` sur cette même grille. Documenter l'origine de K, des poses et de l'échelle. Un `metric_local.json` fournit des chemins et des empreintes à vérifier. La calibration physique demande une mesure indépendante du manifeste et de ses hypothèses de focale. Les captures historiques 9E sans repère commun restent utilisables pour le diagnostic UV0 monoculaire décrit plus haut.
3. **Comparer sur un cadre fixe.** Examiner les lignes corroborées dans la zone choisie et les contradictions à son bord. Pour un PLY candidat jugé exploitable, comparer l'ancre et le candidat avec la même caméra, la même résolution et les mêmes réglages de rendu. Noter la couverture visible gagnée sur la zone, la présence de surfaces doubles ou flottantes et la qualité du raccord. Une vue réservée permet de contrôler le raccord depuis un angle indépendant. Utiliser le nombre de lignes `keep` comme indicateur de sélection et les rendus de contrôle pour mesurer le gain de couverture.

Conserver le manifeste, les rapports et les captures hors de Git. Choisir un dossier de sortie neuf hors du dossier des entrées. La tolérance de cohérence utilise au minimum 1 cm ou 3 % de la profondeur, selon la valeur la plus grande. Le premier essai mesure la couverture et le raccord à cette tolérance. La fidélité des détails plus fins fait l'objet d'une comparaison dédiée.

```powershell
python .\generation\sharp2\metric_fusion_export.py $metricManifest --same-pose --output $outputAudit
```

Le rapport et les masques NPZ scellés classent, dans l'ordre des lignes de chaque PLY secondaire, les candidats corroborés, les hypothèses, les accords de profondeur avec l'ancre, les contradictions et les lignes sans support dans leur propre vue. `anchor_depth_class` code l'inconnu (0), l'accord (1), l'occultation (2) et la contradiction (3). `other_support_count` compte les vues compatibles en excluant la vue source. Une seconde vue qui révèle seule une surface laisse une hypothèse. Une autre vue compatible peut la corroborer. Le masque `keep` indique les lignes qui satisfont le diagnostic de profondeur. Plusieurs lignes peuvent désigner la même région physique. Les photos réservées à la validation restent hors des entrées.

Pour les poses différentes, le passage par le support canonique qualifié reste nécessaire. La carte d'apport texture se calcule séparément avec `observed_uv_bake` et `multiview_uv`, qui travaillent sur un chart commun. La fermeture du mesh et l'ajout de GS relèvent des étapes de complétion et de génération.

#### Choix de représentation GS ou mesh

Le choix du fournisseur géométrique et le choix de représentation sont indépendants. Prévoir une sortie explicite **GS** ou **mesh** à partir de la capture, de la caméra et du support UV0 scellés. Le diagnostic ci-dessus lit la représentation GS existante.

- **GS** conserve les centres, covariances, couleurs SH0 et opacités du candidat. Qualifier la couverture et le détail avec le rasteriseur GS.
- **Mesh** part du raster de surface natif et de ses pixels admis. Réutiliser la construction de faces du [Human Asset Baker](../../tools/sapiens_physics_baker/sphysics/workers/surface_fusion.py) après adaptation du contrat d'entrée. Conserver les frontières d'occlusion et les trous, contrôler les triangles, leur orientation et la fidélité UV face à la photo. Le Baker dispose déjà de `surface_mesh.npz` et de la voie `.sapp` pour la surface observée. Partir de `source_grid_xy` pour convertir les coordonnées `x/(w-1)` du Baker en coordonnées `(x+0.5)/w` du diagnostic 9F. Sur un cas CPU synthétique avec un trou et une discontinuité de profondeur, le worker existant a préservé 234 sommets XYZ et construit 330 triangles sur les pixels admis.

Pour les deux sorties, la comparaison doit conserver la provenance du RGB et des pixels admis. La promotion du mesh dans UE demande en plus un essai natif du chemin `.sapp`.

#### Gabarit humain et cible MetaHuman

Le mesh observé documente la surface visible de la capture. Un gabarit canonique ajoute une topologie stable, des correspondances et un rig pour l'animation. En 9G, évaluer d'abord MHR avec les workers d'ajustement du Baker. SMPL-X reste un comparateur pour la topologie corps, mains et visage. Qualifier les correspondances par région sur un sujet et rattacher chaque Gaussienne admise à une face ou à un support multiface, avec son décalage local et sa covariance. Conserver séparément les couches cheveux et vêtements et les lignes dont le rattachement reste incertain. Réutiliser `canonical_transport` et `qualify_canonical_binding` après validation du repère, de l'échelle et de la pose.

MetaHuman constitue une cible optionnelle lorsque le rig et les expressions MetaHuman sont le livrable recherché. Le flux [Mesh to MetaHuman](https://dev.epicgames.com/documentation/en-us/metahuman/mesh-to-metahuman) ajuste une topologie de tête standard pour créer une MetaHuman Identity. Pour un personnage créé dans Unreal, le [MetaHuman DevKit](https://dev.epicgames.com/documentation/metahuman/metahuman-devkit-in-unreal-engine) expose les bibliothèques C++ et Python [OpenRigLogic](https://github.com/EpicGames/OpenRigLogic) sous licence MIT. L'export DCC fournit les DNA de la tête et du corps. Le DevKit permet de lire ces DNA et d'évaluer le rig hors UE. Les assets de démonstration suivent leur licence Fab.

Premier essai MetaHuman en 9G sur un seul personnage et un niveau de détail figé. Vérifier les indices des triangles et les repères sur la pose neutre, puis comparer deux poses d'expression pour valider le rattachement et le transport. Le rig déplace la surface de support et Sharp2 transporte les GS qui y sont rattachées. Traiter le corps et les couches observées avec leurs propres correspondances. Qualifier le raccord tête-corps et le rendu animé dans UE au jalon 9M.

#### Références amont retenues pour les premiers essais

| Référence revue | Application dans AnatomyProject |
|---|---|
| [GTAvatar](https://github.com/KelianB/GTAvatar/tree/0e30359a56f5db7c4c93b125febc2bbf02c329e4) | Reprendre le principe de texture continue dans un repère local. En 9F, conserver la position subpixel et le pixel source par ligne GS pour comparer les rendus à XYZ fixes. L'entraînement GTAvatar demande une vidéo et des ressources FLAME sous conditions propres. Le premier diagnostic s'exécute avec les dépendances CPU Sharp2 existantes. |
| [MHR et son ajustement PyTorch](https://github.com/facebookresearch/MHR/blob/eaa6b64da221e15cded4d0141bd85870beb5969d/tools/mhr_smpl_conversion/pytorch_fitting.py) | En 9G, comparer le worker MHR70 du Baker sur des observations 2D et l'ajustement dense MHR sur une surface témoin déjà qualifiée. Vérifier la topologie, le niveau de détail et le transport sur une seconde pose avant de lier le RGB UV0 à UV1. Installer le runtime épinglé seulement si le test dense ou les ressources MHR manquent dans le worker utilisé. |
| [RealDenseFace](https://github.com/LinzhouLi/RealDenseFace/tree/7d855a29931c95cc9016f75d49cead60adbcf0a3) et [Pixel3DMM](https://github.com/SimonGiebenhain/pixel3dmm/tree/fcd1fa973c7715b02a8948dfc679dff53cf85924) | Comparateurs pour la tête et la correspondance faciale. Réutiliser les interfaces de qualification 9E pour comparer repères, reprojection et résidus régionaux. Chaque fournisseur demande son environnement isolé et les ressources FLAME autorisées pour l'usage prévu. |
| [xatlas](https://github.com/jpcy/xatlas/tree/f700c7790aaa030e794b52ba7791a05c085faf0c) | Comparateur 9H pour la génération d'îlots et le placement de l'UV2. Mesurer les coutures et la densité de texels en conservant les coordonnées UV1 du modèle anatomique. |

| Couverture CPU déjà présente | Écart à traiter lors du portage |
|---|---|
| `test_hd_anatomy.py`, `test_prepare_9e_evidence.py`, `test_direct_xyz.py` et `test_native_surface_audit.py` couvrent contexte, scellés, génération native et correspondance des sous-ensembles. | Relier en un diagnostic le candidat choisi au contexte UV0 scellé, y compris pour un seul fournisseur. Tester le refus des données altérées et le maintien des centres XYZ hors rayons. |
| `test_photo_uv.py` et `test_native_photo_reference.py` couvrent la projection, les pixels natifs et les frontières de support. | Mesurer séparément la résolution du réseau, la résolution RGB, le raster de travail, la densité de GS et l'empreinte au rendu. |
| `test_sparse_raster.py` et `test_raster_backend.py` couvrent le contrat raster synthétique et la référence de parité. | Pour la couverture optique, il reste à vérifier sur le backend natif les contributions par rayon, l'alpha et la profondeur avec les mêmes identifiants de lignes. |

La [clôture 9E](../9E_CLOSURE.md) suit encore trois contrôles distincts au poste de qualification : revue des planches N0/N1 déjà rendues, comparaison des normales 1B FP32 et 5B BF16 sur le même support avec contrôle du signe et du repère, et régression complète du worker Windows legacy. Réutiliser les artefacts de la campagne pour les deux premiers. Ces contrôles conditionnent le gel 9E et la promotion des normales, tandis que le diagnostic UV0 sur N0 peut être préparé en parallèle.

#### Diagnostic Direct GS surface : densité, couverture et texture (14 décembre 2026)

Essais locaux sur deux photos privées (pilotes A et B), Windows, RTX 4090, gsplat 1.5.3, même profondeur et même caméra dans chaque comparaison. Seuls des chiffres agrégés sont publiés. Aucune validation géométrique ni vue indépendante : hors 0°, les rendus sont jugés à l'œil, et les flags de qualification restent `false`.

**Budget de splats (pilote A).** À 750 000 splats, l'échantillonnage adaptatif donne à une peau lisse presque la même densité qu'un fond uni. Passer à un splat par pixel traité (1 998 728) change le PSNR à 0° de 30,08 à 31,35 dB sur le visage, de 27,13 à 27,27 dB sur un tissu rayé et de 34,02 à 34,35 dB sur le fond (masque alpha ≥ 0,95). La trame disparaît sur la peau ; le PLY passe d'environ 51 à 136 Mo. Les fissures aux bords restent.

**Plafond d'étirement `max_stretch`** (`surface_footprint.footprints`). Les fissures au bord du nez apparaissent sur une marche de profondeur très inférieure au seuil de coupure de 5 % : les empreintes sont limitées à 4 fois la taille locale sur les pentes rasantes. Centres, couleurs et opacités sont identiques entre les variantes. À 1 998 728 splats, part des pixels du recadrage visage sous alpha 0,9 à 0° et PSNR à 0° sur le recadrage entier :

| Pilote | Mesure | 4 | 8 | 16 |
|---|---|---:|---:|---:|
| A | alpha < 0,9 | 5,1 % | 1,2 % | 0,1 % |
| A | PSNR (dB) | 30,15 | 30,42 | 30,04 |
| B | alpha < 0,9 | 5,7 % | 4,0 % | 2,6 % |
| B | PSNR (dB) | 28,36 | 29,90 | 31,53 |

À 750 000 splats, le plafond 8 perd au plus 0,06 dB sur les zones mesurées. À ±15°, 16 allonge des traînées dans des zones que la photo n'a pas observées. Décision : option `--max-stretch` (surface et surface-native), **défaut 4 inchangé** ; 8 est le réglage à essayer.

**SPTEX, lecteur CPU** (pilote A, fenêtres de 192 px, plafond 4). Écart moyen à la photo à 0°, sur 255, pixels opaques seulement, couleur par splat puis texture projective : tissu 8,62 → 1,56 ; œil 7,42 → 1,25 ; nez 4,13 → 1,75 ; mâchoire et cheveux 5,76 → 1,49. La variante affine est équivalente à 0,001 près. La texture vient de la photo comparée : ce résultat vérifie le lecteur, pas la géométrie. À 15°, les trous du nez et de la mâchoire sont identiques avec et sans texture (pixels opaques : 92 % → 84 % et 79 % → 52 % entre 0° et 15°). La couverture doit donc être traitée avant un lecteur SPTEX GPU.

```powershell
python .\generation\sharp2\engine.py $photo --quality direct --sampling surface --max-stretch 8 --output $output
```

#### Masque des zones non soutenues par la photo (14 décembre 2026)

`observation_mask.py` classe chaque pixel d'une vue tournée : **trou** (alpha < 0,9), **rasant** (plus de la moitié de l'alpha vient de splats dont la normale fait plus de 75,5° avec le rayon source) ou **soutenu**. « Soutenu » ne veut pas dire exact : c'est seulement ce que la vue source appuie. Les bords hors champ comptent comme trous.

Pilote A, 749 999 splats dont 65 475 rasants, part des pixels de l'image entière :

| Plafond | Lacet | Soutenu | Rasant | Trou |
|---|---:|---:|---:|---:|
| 4 | 0° | 94,7 % | 4,9 % | 0,3 % |
| 4 | ±15° | 54,7 à 54,8 % | 4,4 à 4,9 % | 40,4 à 40,9 % |
| 8 | 0° | 94,3 % | 5,6 % | 0,1 % |
| 8 | ±15° | 54,0 % | 6,2 à 6,8 % | 39,2 à 39,8 % |

À l'œil, le rasant tombe sous le menton, sur l'arête du nez et au bord des cheveux ; les grands trous sont l'ombre du sujet sur le fond et le hors champ. Relever le plafond remplace surtout du trou par du rasant : il ne crée pas d'observation.

```powershell
python .\generation\sharp2\observation_mask.py $job --output $output --angles 0 -15 15
```

### Étapes de portage

**PR A (fusionnée dans la PR #5)** : documentation et traçabilité du prototype. La PR suivante peut être préparée sans attendre le GPU mais doit rester sans activation 9F dans 9E. Ne pas réimporter un historique privé entier.

**PR B — portage sélectif du CPU** : inventorier les 162 tests privés et les tests existants en monorepo; porter les invariants manquants et fixtures synthétiques nettoyées. Réutiliser fonctions existantes; conserver les oracles de référence seulement comme tests quand une implémentation de production existe déjà. Créer une CI Sharp2 isolée avec dépendances CPU épinglées après lecture des contraintes; un workflow physique vert ne qualifie pas Sharp2. Reproduire le socle 9E sur mêmes dépendances. Chaque test historique doit être mappé vers un test natif, conservé, ou explicitement remplacé avec motif; aucune suppression silencieuse. Les 162 tests historiques ne sont pas un objectif artificiel de comptage.

**PR C — adaptateur lecture seule** : contexte 9E scellé, versions, caméra, masques, normal/pointmap, compatibilité des faces, source_row, visibilité, contributions et observation group. Sorties diagnostics dans un dossier nouveau hors Git. Parité gsplat (classic/antialiased, poids one-hot, alpha et D; tie-break, terminaison, filtres); comparaison du rejeu CPU à backend natif. Aucune adoption de diagnostics comme vérité si caméra, binding ou visibilité ne sont pas qualifiés. F_ready inchangé.

**PR D — résolution et hiérarchie** : 9F.8 historique : covariance tangentielle/épaisseur normale, Jacobienne projetée, direction faible, redondance et densité utile; quatre couvertures distinctes. Raffinement intra-face et quadrature adaptative, sous-échantillonnage = unresolved. Réutiliser les champs et contrôles 9E. Pas de nouveaux GS.

**PR E — atlas et gate** : 9F.9–11 historiques. Stockage sparse par blocs et chart/tile/révisions, meilleure observation par région/fréquence, mémoire et cache, politique régionale, comparaison cumulative à R0 et version précédente. Protocole photo et vrais holdouts, ROI critiques, rejet local. UV2 atlas de phase 9H préparé mais pas publié. CPU et Windows, GPU réel, temps/RAM/VRAM mesurés; ne pas augmenter artificiellement les seuils pour passer.

**PR F — anatomie personnalisée (9G), puis atlas (9H), puis multiphoto (9I)** : préparer l'identité et les correspondances, valider le bake monoculaire et le référentiel d'atlas avant fusion des observations ; les portes T1–T5 9E applicables et l'adaptateur doivent être qualifiés avant toute promotion. Comparer RealDenseFace/Pixel3DMM/MHR/SAPIENS/DP2; caméra et shape session explicites, transformations qualifiées. La même personne doit être confirmée par l'appelant, pas déduite automatiquement; pose/expression/lumière/tenue séparées, une photo HD locale ne doit pas être diluée. 20–50 photos n'est qu'une hypothèse de départ. Le monoculaire reste autonome.

**PR G et suivantes** : 9J support invisible et matériaux, 9K densification, 9L raccord puis 9M export/Baker/UE. Initialiser les nouveaux GS à partir de surface validée et offset régularisé, covariance SPD et provenance, pas simple concaténation de PLY. Nouveaux GS optimisés d'abord, anciens fiables protégés, optimisation locale transactionnelle et rollback. Aucun réseau de complétion nécessaire à l'exécution VR par défaut. Valider à nouveau le contrat de source, de stockage, de mapping, le build natif et la VR. Apprentissage 10 ensuite si bénéfice mesurable.

## 6. Registre de connaissances vivant

Pour chaque nouvelle étude : date de revue, lien primaire, version/commit/checkpoint, licence, données et métrique, preuve de code lue, preuve d'exécution ou absence, compatibilité de formats et runtime, limites, décision (retenu/comparateur/différé/rejeté) et raison, essai ou ablation, emplacement des tests et critères de réexamen. Conserver les résultats négatifs et éviter les conclusions issues de rendus non contrôlés. Les liens non résolus restent archivés, explicitement non validés. Ne pas changer le manifeste des dépendances sur simple mention d'un papier.

Ajouter les résultats d'une PR dans les docs fonctionnelles au lieu de créer un dossier moteur par version. Garder les références et empreintes des archives historiques; le registre et la roadmap ne remplacent pas les docs T1–T5, les contrats ou les résultats. Après chaque PR, mettre à jour l'état testé/non testé, le lien du commit et les blocages.
