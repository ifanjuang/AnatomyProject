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

**PR A (présente)** : documentation et traçabilité, aucun code. La PR suivante peut être préparée sans attendre le GPU mais doit rester sans activation 9F dans 9E. Ne pas réimporter un historique privé entier.

**PR B — portage sélectif du CPU** : inventorier les 162 tests privés et les tests existants en monorepo; porter les invariants manquants et fixtures synthétiques nettoyées. Réutiliser fonctions existantes; conserver les oracles de référence seulement comme tests quand une implémentation de production existe déjà. Créer une CI Sharp2 isolée avec dépendances CPU épinglées après lecture des contraintes; un workflow physique vert ne qualifie pas Sharp2. Reproduire le socle 9E sur mêmes dépendances. Chaque test historique doit être mappé vers un test natif, conservé, ou explicitement remplacé avec motif; aucune suppression silencieuse. Les 162 tests historiques ne sont pas un objectif artificiel de comptage.

**PR C — adaptateur lecture seule** : contexte 9E scellé, versions, caméra, masques, normal/pointmap, compatibilité des faces, source_row, visibilité, contributions et observation group. Sorties diagnostics dans un dossier nouveau hors Git. Parité gsplat (classic/antialiased, poids one-hot, alpha et D; tie-break, terminaison, filtres); comparaison du rejeu CPU à backend natif. Aucune adoption de diagnostics comme vérité si caméra, binding ou visibilité ne sont pas qualifiés. F_ready inchangé.

**PR D — résolution et hiérarchie** : 9F.8 historique : covariance tangentielle/épaisseur normale, Jacobienne projetée, direction faible, redondance et densité utile; quatre couvertures distinctes. Raffinement intra-face et quadrature adaptative, sous-échantillonnage = unresolved. Réutiliser les champs et contrôles 9E. Pas de nouveaux GS.

**PR E — atlas et gate** : 9F.9–11 historiques. Stockage sparse par blocs et chart/tile/révisions, meilleure observation par région/fréquence, mémoire et cache, politique régionale, comparaison cumulative à R0 et version précédente. Protocole photo et vrais holdouts, ROI critiques, rejet local. UV2 atlas de phase 9H préparé mais pas publié. CPU et Windows, GPU réel, temps/RAM/VRAM mesurés; ne pas augmenter artificiellement les seuils pour passer.

**PR F — anatomie personnalisée (9G), puis atlas (9H), puis multiphoto (9I)** : préparer l'identité et les correspondances, valider le bake monoculaire et le référentiel d'atlas avant fusion des observations ; les portes T1–T5 9E applicables et l'adaptateur doivent être qualifiés avant toute promotion. Comparer RealDenseFace/Pixel3DMM/MHR/SAPIENS/DP2; caméra et shape session explicites, transformations qualifiées. La même personne doit être confirmée par l'appelant, pas déduite automatiquement; pose/expression/lumière/tenue séparées, une photo HD locale ne doit pas être diluée. 20–50 photos n'est qu'une hypothèse de départ. Le monoculaire reste autonome.

**PR G et suivantes** : 9J support invisible et matériaux, 9K densification, 9L raccord puis 9M export/Baker/UE. Initialiser les nouveaux GS à partir de surface validée et offset régularisé, covariance SPD et provenance, pas simple concaténation de PLY. Nouveaux GS optimisés d'abord, anciens fiables protégés, optimisation locale transactionnelle et rollback. Aucun réseau de complétion nécessaire à l'exécution VR par défaut. Valider à nouveau le contrat de source, de stockage, de mapping, le build natif et la VR. Apprentissage 10 ensuite si bénéfice mesurable.

## 6. Registre de connaissances vivant

Pour chaque nouvelle étude : date de revue, lien primaire, version/commit/checkpoint, licence, données et métrique, preuve de code lue, preuve d'exécution ou absence, compatibilité de formats et runtime, limites, décision (retenu/comparateur/différé/rejeté) et raison, essai ou ablation, emplacement des tests et critères de réexamen. Conserver les résultats négatifs et éviter les conclusions issues de rendus non contrôlés. Les liens non résolus restent archivés, explicitement non validés. Ne pas changer le manifeste des dépendances sur simple mention d'un papier.

Ajouter les résultats d'une PR dans les docs fonctionnelles au lieu de créer un dossier moteur par version. Garder les références et empreintes des archives historiques; le registre et la roadmap ne remplacent pas les docs T1–T5, les contrats ou les résultats. Après chaque PR, mettre à jour l'état testé/non testé, le lien du commit et les blocages. La présente opération ne prétend pas intégrer le code 9F ni exécuter des tests CPU/GPU dans ce dépôt.
