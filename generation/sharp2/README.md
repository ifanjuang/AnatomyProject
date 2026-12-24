# Sharp2 0.3.0-dev14.23.7A — Native metric grade / A-B qualification

Sharp2 est un plugin de reconstruction progressive pour LichtFeld. Le chemin actif est indépendant de ComfyUI.

**Repères :** [manifeste de run](RUN_MANIFEST.md) · [contrats](contracts/README.md) · [qualification faciale](FACIAL-FIDELITY-QUALIFICATION.md) · [roadmap atlas](FIDELITY-ATLAS-ROADMAP.md) · [historique des versions](docs/history/README.md) · [clôture 9E](../../docs/9E_CLOSURE.md)

Les sections ci-dessous vont de la version la plus récente à la plus ancienne.

## Dev14.23.7A — Normalisation SHARP mesurée dans le composeur

Le mode Enhanced utilise la profondeur Z métrique du SHARP natif et la vraie échelle du composeur, sans facteur empirique 3.4 ni correction globale a posteriori. Le grade percentile reste un mode de comparaison, pas une validation géométrique multivue. `qualify-multisource.ps1 -SmokeImage <photo>` conserve en plus une référence SHARP native non calibrée dans `native_reference/` avec provenance et empreintes. Le rapport `geometry_checks/<frame>.json` est écrit même si l'étape de correction échoue. Aucun changement de profil, de versions des moteurs ou du viewer. Voir `docs/history/DEV14_23_7A_METRIC_GRADE.md`.

## Dev14.23.6C — Qualification locale et transaction multisource (pilote)

`qualify-multisource.ps1 -SmokeImage <photo>` vérifie le worker déjà installé, les tests ciblés, les deux parités CUDA, le raster gsplat et un vrai R0 Enhanced à 1 MP. Aucun changement de profil, installation ou téléchargement de dépendances; la reconstruction peut télécharger ses poids habituels. Sans photo, tests uniquement. `-CpuOnly` désactive CUDA; `-FullSuite` demande la suite complète. Logs et rapport JSON sous `validation_reports/`.

`multisource.ps1 <job_R0> --sapiens <raw.npz> --moge <raw.npz>` réutilise les adaptateurs natifs et GeometryEvidence; un seul des deux fichiers est suffisant. `--transport` active une transaction R0 vers R1 indépendante, préservant les octets du PLY initial et les attributs non modifiés. Le transport hybride est refusé hors du support intégral et aux coupures du graphe. Aucun R2 ni sélection automatique en production. Voir `docs/history/DEV14_23_6C_LOCAL_TEST.md` pour les contrats et la procédure. Tests CPU complets 647 réussis, 24 ignorés (autoload pytest externe désactivé). Tests GPU et inférences natives multisources à effectuer sur le poste.

## Dev14.23.6A/B — evidence géométrique multisource (expérimental)

Adaptateur natif MoGe-3 (hors ligne) et module `geometry_evidence.py`: admission conservatrice de cartes déjà alignées, arbitrage des désaccords, coupures de graphe et une contrainte de normales externe facultative. Le solveur existant est réutilisé. Ce module fournit une proposition numérique, pas une reconstruction Enhanced qualifiée. Les chemins CLI et les protections précédentes restent inchangés. Voir `docs/history/DEV14_23_6B_GEOMETRY_EVIDENCE.md`. Tests CPU: 641 réussis, 24 ignorés, 0 échec. Aucun test CUDA ou inférence native.

## Dev14.23.5 — UE Viewer Manager (synchronisation des dépôts)

UE5 est le visualisateur actif; Unity demeure disponible pour les anciennes installations. Le menu (`.\menu.ps1`) propose un gestionnaire des visualisateurs, détecte les exécutables Game dans les chemins UAT usuels et inspecte une copie Git sans modifier son contenu. La récupération de la révision auditée se fait dans un nouveau dossier, sans activer ni compiler automatiquement un build. Révision UE auditée : `687f7e2034a529d0660d00a5635a10ff643621e6`.

Les dossiers de PLY sont transmis au lanceur StableSplat partagé (`-Asset`, `-Library`, `-LibraryUI`); un PLY sélectionné seul utilise `-Splat`. Le mode `-AsyncPly` est opt-in, réservé aux dossiers et nécessite un build patché; il est réinitialisé à chaque changement d'exécutable. Toutes les PLY directement présentes dans un dossier sont des images de la séquence : séparer les variantes, les LOD et les caches. Les candidats Enhanced validés ne sont ouverts comme dossiers que s'ils sont les seuls PLY et sans échelle secondaire. Le menu ne prétend pas qualifier un exécutable ni la lecture GPU. Les modules `viewer_exchange` sont une copie de secours épinglée à `0e2a198` pour l'archive autonome; dans le monorepo le lanceur utilise les modules StableSplat existants. Voir `docs/history/DEV14_23_5_VIEWER_MANAGER.md`.

## Dev14.23.4 — Menu autonome de préparation et de visualisation

Depuis le dossier Sharp2 (`sharp2/` après import dans StableSplat), lancer `powershell -NoProfile -File .\menu.ps1`. Le menu accepte une photo, une vidéo, un dossier d'images, un GS existant ou un manifeste d'asset. Il utilise le worker déjà installé, attend sa sortie complète, sélectionne le candidat Enhanced validé par empreintes ou l'original, puis ouvre le visualisateur choisi. Les chemins des exécutables et le choix de moteur sont mémorisés dans `%LOCALAPPDATA%/StableSplat/menu.json`. La reconstruction indépendante par image n'est pas une stabilisation vidéo StableSplat.

- Unity : PLY/SPZ/SPX/SOG. Le build VR existant accepte un chemin positionnel et peut retomber sur Desktop. Pour Desktop explicite, utiliser le build séparé et son manifeste de mode (PR Splatviewer_VR #34, compilation non qualifiée).
- UE5 : utiliser l'exécutable Windows Game du laboratoire Splatviewer_UE, compilé avec le backend Guwinston. `-Splat="..." -d3d12 -sm6 -vr` ou `-desktop -nohmd`. PLY seulement; une séquence ouvre sa première image. Aucun binding ni changement d'échelle automatique. Sélectionner l'exécutable Game réel dans `Binaries/Win64`, pas le bootstrap d'archive qui peut se terminer avant son processus enfant. Ni le lancement ni le manifeste ne prouvent la disponibilité GPU.
- `python viewer_sources.py "Q:\\GS_Tools\\Splatviewer_UE_source"` récupère une copie Git sélective et détachée de `ifanjuang/Splatviewer_VR` au commit `6f5727534f68aa2a79bc998b62e42f785e390557`. Ne télécharge pas le SDK Unreal, ne construit pas le renderer. Choisir un dossier neuf. Voir `docs/history/DEV14_23_4_VIEWER_MENU.md`.

Le viewer reste un projet séparé, sans dépendance Python/IA. Les identités et les attributs physiques du contrat d'asset ne sont pas encore consommés par les viewers; l'ouverture du PLY ne les qualifie pas.

## Dev14.23.3 — Engine Registry

`engine-registry.json` centralise les profils d'exécution, les dépôts, les capacités et les dépendances sémantiques déclarées. Les révisions Git restent dans `sources-lock.json`, et les contraintes de packages dans les deux fichiers `worker-constraints*.txt`. Les scripts Python/PowerShell utilisent ce catalogue commun. `python engine_registry.py --profile next --capability normals` est une consultation hors ligne, pas une preuve d'installation. `python audit_dependencies.py` inspecte l'interpréteur courant. Les versions existantes sont conservées; aucune migration sémantique ou nouvelle qualification CUDA n'est revendiquée.

## Dev14.23.2 A — VR Asset Contract pilot

Accepted Enhanced topology candidates now publish an optional versioned `.asset.json` manifest with the unchanged native PLY and row-aligned uint64 identities. See [the contract and portable fixture](contracts/README.md). Validate with `python vr_asset.py <manifest>`. Viewer sidecar ingestion, compression, LOD, persistent cross-revision IDs and physical bindings are not qualified yet. The semantic/provider migration remains separate.

## Dev14.23.1 — Raffinement géométrique local

Solveur LM en sous-espace optionnel, avec alternatives historiques et protections transactionnelles conservées. Voir `docs/history/DEV14_23_1_LOCAL_LM.md` et `docs/history/DEV14_23_ENHANCED_NEXT.md` pour Enhanced et les profils CUDA isolés.

## Dev14.22.3 — Détail photographique et normales par Gaussian

Voir `docs/history/DEV14_22_3_MULTISOURCE_DETAIL.md` : mode `multisource` opt-in, tenseurs de structure du résidu RGB, corroboration optionnelle des normales externes et NPZ associé au PLY final. Le mode historique reste inchangé.

## Dev14.18.3 — Résidence raster et visibilité

Voir `docs/history/DEV14_18_3_RESIDENT_VISIBILITY.md` : tenseurs de validation résidents, attribution optionnelle par gradient RGB, checkpoints différentiels et verrou système.

## Dev14.18.3 — Validation transactionnelle

La validation transactionnelle est maintenant raccordée au worker HD Direct GS (`--hd-mode color` ou `coverage`). L’original est conservé. La proposition photométrique doit passer une évaluation indépendante RGB, alpha, profondeur attendue et couverture par tuile avant publication. Le moteur CPU conserve les révisions et permet les modifications topologiques avec provenance; il ne réalise pas encore les algorithmes de subdivision/fusion. Voir `docs/history/DEV14_18_3_INTEGRATION.md` pour le périmètre, la reprise et le test CUDA obligatoire.

## Pipeline actif

- **SHARP Native** : SHARP monoculaire avec focale connue/verrouillée.
- **DP2 → Direct GS** : Depth Pro 2 métrique, puis construction GS déterministe en repère caméra OpenCV.
- **SHARP + DP2** : grade de la profondeur native en unités caméra, injection radiale dans le composeur avant activation des tailles, audit de normalisation et de reprojection avant la `scene scale`.
- **Few-view** : VGGT-Ω pour géométrie/caméras globales, RoMa-Ω pour les contraintes denses, pycolmap uniquement comme BA de raffinement conditionnel, export COLMAP natif vers LichtFeld. La réutilisation d’une échelle métrique VGGT vers une vue sans recouvrement exige deux calibrateurs frontaux indépendants par défaut.

Chaque calcul neuronal s'exécute dans un worker isolé. Après fermeture du worker CUDA, un PLY valide peut être chargé comme nouveau snapshot GS. Le précédent GS n'est masqué qu'après réussite du chargement. Un snapshot antérieur peut rester chaud; les plus anciens restent sur disque.

## Contrat caméra / échelle

- `f_px` est toujours exprimé en pixels à la résolution réellement envoyée au moteur.
- Un resize de largeur `W0 → W1` impose `f1 = f0 × W1/W0`.
- DP2 fournit un **Z caméra métrique**, pas une distance radiale.
- La `scene scale` multiplie uniformément XYZ et tailles des Gaussiennes; elle ne modifie jamais la focale.
- SHARP+DP2 utilise le `global_scale` réel du composeur; le diagnostic historique `1/3.4` n'est plus utilisé dans le chemin actif. Le grade histogramme ne constitue pas un contrôle de correspondances spatiales. La validation géométrique indépendante reste nécessaire.
- Le BA few-view garde focale et principal point fixes par défaut. Le raffinement de focale est opt-in.

Voir `docs/history/DEV11_GEOMETRY_CONTRACT.md`, `docs/history/DEV11_MULTIVIEW_LIGHTFIELD.md` et `docs/history/DEV11_STAGED_GS_HANDOFF.md`.

## Installation

`setup.ps1` crée `.sharp2-worker` en Python 3.13, installe PyTorch CUDA 12.8 et les sources épinglées dans `sources-lock.json`. Les dépendances sémantiques SAM/Marigold sont installées par défaut; utiliser `-SkipSemantic` pour les omettre.

Validation CPU / environnement :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\validate.ps1
```

Si l'installation a été faite avec `-SkipSemantic` :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\validate.ps1 -SkipSemantic
```

Smoke test GPU réel :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\validate.ps1 -SmokeImage "Q:\Inputs\test.jpg"
```

## Limites de validation

Les tests CPU couvrent les conventions, formules, exports et politiques de sécurité, mais ne remplacent pas la validation réelle sur RTX 4090 : poids DP2/SHARP, offset d'injection réel, pycolmap installé, RoMa-Ω/VGGT-Ω sous Windows et chargement/handoff dans l'instance LichtFeld installée.

Les poids Depth Pro 2 ont leurs propres conditions de licence. Vérifier les licences des modèles avant tout usage hors recherche autorisée.

Les anciennes notes de développement sont conservées sous `docs/history/` et ne décrivent pas le comportement actuel.

## Dev11.5 guarded splat registration

Optional SplatReg corroboration is available after DP2/VGGT/RoMa metric alignment. It is deliberately refinement-only: the metric pose remains authoritative and SplatReg may only provide a small SE(3) correction that passes covariance, ambiguity and held-out geometry gates. See `docs/history/DEV11_SPLATREG_REFINE.md`.

REFINE is available only as a final post-LichtFeld pruning candidate through `refine_prune_adapter.py`. The adapter preserves Sharp2/LichtFeld non-vertex PLY metadata and requires a subsequent render-quality gate before snapshot promotion.

See [Dev11.7 metric graph audit](docs/history/DEV11_7_METRIC_GRAPH.md).

See docs/history/DEV11_8_HANDOFF.md for experimental metric handoff helpers and limitations.

Dev11.9: see [weighted graph notes](docs/history/DEV11_9_WEIGHTED_GRAPH.md).

See docs/history/DEV12_0_SH_ROTATION.md for the current candidate export limitations.

Dev12.1: see [transaction notes](docs/history/DEV12_1_TRANSACTION.md).

### Dev12.2
See [real-view fusion selection](docs/history/DEV12_2_REAL_VIEW_FUSION.md). Experimental offline primitive; not enabled in the plugin pipeline.

Dev12.3: optional metric candidate export, see [docs/history/DEV12_3_METRIC_CANDIDATE.md](docs/history/DEV12_3_METRIC_CANDIDATE.md).

See [Dev12.4 spatial deduplication](docs/history/DEV12_4_DEDUP.md).

See [Dev12.5 metric export](docs/history/DEV12_5_METRIC_EXPORT.md).

## Dev13.1
See docs/history/DEV13_1_INTEGRATION.md for worker manifest, metric job export and REFINE candidate orchestration.

### Dev14.19 — Adaptive Confidence (pilot)

Le diagnostic `--hd-visibility` exporte aussi les mesures d'empreinte sur la grille de profondeur originale et une priorité de raffinement conservatrice, calculées en PyTorch sur le device actif. Voir [docs/history/DEV14_19_CONFIDENCE.md](docs/history/DEV14_19_CONFIDENCE.md) pour le contrat et les limites. Aucun changement de géométrie automatique.

## Dev14.19.1 — Surface & Normal Evidence

Optional aligned geometric normal maps and independent device-native depth, normal and axial support evidence; see [docs/history/DEV14_19_1_NORMAL_EVIDENCE.md](docs/history/DEV14_19_1_NORMAL_EVIDENCE.md). The HD diagnostic remains read-only with respect to geometry. CUDA validation is outstanding.

## Dev14.19.2 — GPU anisotropic neighborhood pilot

Bounded scale-binned spatial search and separate GS/depth/external normal agreement diagnostics in the HD visibility pipeline. See [docs/history/DEV14_19_2_GPU_NEIGHBORHOOD.md](docs/history/DEV14_19_2_GPU_NEIGHBORHOOD.md). CPU tests passed; CUDA validation outstanding. No geometry edits.

## Dev14.20 — multiband fusion pilot

Opt-in `--human-fusion multiband` for the aligned Enhanced human guidance path,
with optional geometric normals, plus separate tangent/layer and operation
review diagnostics in HD Direct GS. See [docs/history/DEV14_20_MULTIBAND.md](docs/history/DEV14_20_MULTIBAND.md).
Legacy behavior stays default. CPU tests pass; CUDA and real-photo validation
remain outstanding.

## Dev14.20.2 — Source adapters

See [docs/history/DEV14_20_2_SOURCE_ADAPTERS.md](docs/history/DEV14_20_2_SOURCE_ADAPTERS.md) for prior-art review, explicit SAPIENS scale conventions, DP2 and Marigold contracts, optional official HF exporter and LiteCalib diagnostic.

### Dev14.20.3 — Cross-source admission (experimental)
See [docs/history/DEV14_20_3_CROSS_SOURCE.md](docs/history/DEV14_20_3_CROSS_SOURCE.md). `--human-fusion multiband-guarded` checks recorded pointmap reprojection and spatial depth agreement before applying the pilot fusion. Manual focal remains authoritative; incompatible depth guidance preserves the reference. Existing default `legacy` is unchanged. Diagnostics do not validate absolute metric scale.

### Dev14.20.3.1 — Local admission (experimental)
See [docs/history/DEV14_20_3_1_LOCAL_ADMISSION.md](docs/history/DEV14_20_3_1_LOCAL_ADMISSION.md). The guarded mode now excludes locally contradictory depth pixels before graph diffusion, checks local normal corroboration and exports the admission map. `benchmark_depth_sources.py` compares explicitly aligned axial metric Z maps on a shared camera and common valid support, without scale fitting. No new predictor is automatically run. Default legacy behavior unchanged.

### Dev14.20.4 — native sampler and screened fusion pilot

See [docs/history/DEV14_20_4_SAMPLER_SCREENED.md](docs/history/DEV14_20_4_SAMPLER_SCREENED.md) for limitations, presets and commands. Existing legacy fusion default is unchanged.

### Dev14.20.5 — Graph multigrid

`screened-guarded` now uses a graph-preserving multigrid PCG preconditioner by default; `preconditioner: jacobi` in JSON restores the old solver. See [docs/history/DEV14_20_5_GRAPH_MULTIGRID.md](docs/history/DEV14_20_5_GRAPH_MULTIGRID.md) and `docs/history/results/BENCHMARK_MULTIGRID_CPU.json`. Legacy human fusion is unchanged. CPU tests only; CUDA and UHD remain experimental.

## Dev14.20.6 — Enhanced ray transaction pilot

Optional `--human-method ray-transaction` with `--human-fusion screened-guarded` protects projected finite support and compares candidate depth/appearance to a fixed DP2+SHARP baseline. See [docs/history/DEV14_20_6_ENHANCED_TRANSACTION.md](docs/history/DEV14_20_6_ENHANCED_TRANSACTION.md). CPU mock-raster tests only; native CUDA unverified.

Experimental hybrid covariance transport: `--human-method ray-hybrid-transaction` (with `--human-fusion screened-guarded`); see [docs/history/DEV14_21_HYBRID_TRANSPORT.md](docs/history/DEV14_21_HYBRID_TRANSPORT.md).

Experimental device-native hybrid transport: `--human-method ray-hybrid-torch-transaction`. See [docs/history/DEV14_21_1_TENSOR_TRANSPORT.md](docs/history/DEV14_21_1_TENSOR_TRANSPORT.md); FP64 internal geometry, CPU tests only. Benchmark: `python benchmark_hybrid_transport.py --device cuda`.

### Dev14.22 experimental topology pilot (Direct GS only)

See [docs/history/DEV14_22_TOPOLOGY_PILOT.md](docs/history/DEV14_22_TOPOLOGY_PILOT.md). Use `refine-topology.ps1 -Job <job> -Operation split` or `merge`. Separate output, original PLY preserved; all topology proposals are subject to paired raster validation. This is not yet a native Enhanced/ML-SHARP topology stage.

### Dev14.22.1 individual child normals

See [docs/history/DEV14_22_1_CHILD_NORMALS.md](docs/history/DEV14_22_1_CHILD_NORMALS.md). The optional Direct GS topology worker now samples child normals on the native depth grid and proposes moment-constrained differential covariance orientation, with shared-covariance fallback. `-SplitFraction 0.6 -ChildNormals adaptive` (default fraction remains 0.5). No automatic native Enhanced integration.

### Dev14.22.2 curvature-guided placement (opt-in)

`refine-topology.ps1 -Job <job> -Operation split -SplitPlacement adaptive -SplitFraction 0.5 -ChildNormals adaptive`

Four tangent directions and three bounded separations, using native depth normals. Preserves statistical moments and reuses footprint admission / transaction rollback. Fixed placement remains default. See `docs/history/DEV14_22_2_ADAPTIVE_PLACEMENT.md` for assumptions, tests and research.

### Dev14.22.4 contextual density (opt-in)

`refine-topology.ps1 -Job <job> -Operation split -Contextual -FitSteps 32 -SplitPlacement multisource` uses anisotropic neighbor evidence and selected-row color fitting before accepting a topology edit. See [docs/history/DEV14_22_4_CONTEXTUAL_DENSITY.md](docs/history/DEV14_22_4_CONTEXTUAL_DENSITY.md). Direct GS / SH0 only; numerical CPU reference tests are not CUDA parity tests.

### Dev14.22.5: bounded linear-color solver (opt-in)

`refine-topology.ps1 -Job <job> -Operation split -Contextual -ColorSolver direct -FitSteps 32 -SplitPlacement multisource` uses matrix-free projected quadratic fitting for SH0 parent/child colors, with the existing transaction. Adam remains default. See [docs/history/DEV14_22_5_DIRECT_COLOR.md](docs/history/DEV14_22_5_DIRECT_COLOR.md) and `benchmark_direct_color.py` for comparable objectives, timings and limitations.

### Dev14.22.6: sequential loss-aware topology (opt-in)

`refine-topology.ps1 -Job <job> -Operation split -Contextual -LossAware -ColorSolver direct -FitSteps 32 -LocalGroups 8 -MaxNew 12 -SplitPlacement multisource` compares parent-only color fitting against fitted 2/3/4-child proposals, with a hard growth budget and cumulative transaction guards. See [docs/history/DEV14_22_6_LOSS_AWARE_TOPOLOGY.md](docs/history/DEV14_22_6_LOSS_AWARE_TOPOLOGY.md) for units, settings, CPU tests and limitations. Direct GS / SH0 only; full-scene paired evaluation, no native Enhanced integration.

## gsplat 1.6 migration (Dev14.22.7)

See [docs/history/DEV14_22_7_GSPLAT_MIGRATION.md](docs/history/DEV14_22_7_GSPLAT_MIGRATION.md). The migration is opt-in and switches the worker only after local CUDA parity checks; the legacy worker is retained.

### Dev14.22.8 — audit amont et compatibilité

Voir [docs/history/DEV14_22_8_UPSTREAM_AUDIT.md](docs/history/DEV14_22_8_UPSTREAM_AUDIT.md) pour les révisions comparées, le correctif ML-SHARP réservé au worker moderne, le contrat SAPIENS et les migrations différées. `audit-dependencies.ps1` génère un inventaire en lecture seule. La validation native Windows/CUDA reste requise.

### Dev14.22.9 — local cached color solver (opt-in)

`refine-topology.ps1 -Job <job> -Operation split -Contextual -LossAware -ColorSolver cached -FitSteps 32 -LocalGroups 8 -MaxNew 12 -SplitPlacement multisource` extracts frozen compositing columns for 1–4 selected SH0 colors, uses the gsplat 1.6 sparse basis when available, and solves a tiny box-constrained quadratic. Dense parity and full-scene transaction checks remain authoritative. Legacy backend can use dense cached columns; matrix-free direct fallback on cache mismatch/large groups. See [docs/history/DEV14_22_9_CACHED_COLOR.md](docs/history/DEV14_22_9_CACHED_COLOR.md) and `docs/history/results/BENCHMARK_CACHED_COLOR_CPU.json`. Native CUDA validation still required.

### Dev14.22.10 — bounded local geometry (opt-in)

Add `-GeometryRefine` to the contextual loss-aware topology command. Compares small tangent position, tangential scale and opacity proposals on the recolored parent and best admissible split; refits colors and keeps the existing full-render transaction guards. No orientation update, no native Enhanced integration, no validated CUDA performance. See [docs/history/DEV14_22_10_LOCAL_GEOMETRY.md](docs/history/DEV14_22_10_LOCAL_GEOMETRY.md).

### Dev14.23 — Enhanced native topology and CUDA 13.2 candidate

`--enhanced-topology` runs the existing loss-aware topology and bounded geometry worker after native Enhanced inference, in linear RGB, with a separate native SHARP PLY candidate. The original stays untouched. `migrate-gsplat.ps1 -Next` prepares the isolated PyTorch 2.15/CUDA 13.2 profile and requires native checks plus a real image before activation. See [docs/history/DEV14_23_ENHANCED_NEXT.md](docs/history/DEV14_23_ENHANCED_NEXT.md) for commands, restrictions and rollback.

**Dev14.23.7F (candidat local)** : rejeu régional non publiant sur un job scellé, garde active des reliefs 3D, atténuation locale et audit orbital ±45° en mémoire. `replay-native.ps1 -Job <job> -Regional -PerspectiveAudit`. Masque aligné PNG/NPZ facultatif et préflight CUDA/MSVC. Voir `docs/history/DEV14_23_7F_FINAL.md` pour les limites et la qualification.

## Boutons Orbit, Generative orbit 360° et ArtiFixer (expérimental)

Dans le menu (`desktop_menu.py`), chaque bouton ouvre une fenêtre puis lance l’outil dans le journal, avec **Cancel**. ComfyUI doit être démarré. Aucune génération réelle n’a encore été exécutée.

| Bouton | Guide | Sortie |
|---|---|---|
| Orbit ±15–90° / 360° (pas de 15°, 30° par défaut) | splat (PLY + focale, 45° au plus) ou maillage ; 73 images au-delà de 45° | images, vidéo, scène COLMAP ; réoptimisation du splat en option |
| Generative orbit 360° | maillage seulement : un splat tiré d’une photo n’a pas de dos | images, vidéo, scène COLMAP |
| ArtiFixer | scène COLMAP (la dernière orbite est proposée) | vues corrigées, via Docker |

**Seconde photo (facultative)** — *Final photo* est posée comme guide à la dernière image, ou à l’azimut choisi (180 = dos) ; `--photo-finale`, `--angle-finale`. Elle doit montrer la même personne, dans la même pose et avec le même cadrage que le maillage sous cet angle, sinon les deux guides se contredisent. Elle n’entre pas dans la scène COLMAP comme observation (caméra inconnue). Non gérée avec CrossView.

**Maillage** — deux sources, au choix :

- corps **posé** SAM 3D Body (`.npz`, avec `morpho.npz` de l’atelier pour les faces) : pose de la photo, sans texture ni cheveux ;
- export `.glb` de l’atelier avec `<nom>_camera.json` (écrit à chaque export depuis cette version) : texturé, visage calé sur la photo, mais corps **au repos**, donc pour un cadrage en buste.

L’atelier conserve la morphologie (formes et échelles), pas la pose. Décrire cheveux et vêtements dans le champ *Prompt* : le guide ne les montre pas.

**Presets et paramètres** — chaque fenêtre a une liste *Preset* puis des champs : largeur, images, graine, force du ControlNet, part des étapes guidées (Orbite) ; modèle 1.3B ou 14B (ArtiFixer). Voir [`docs/MOTEURS.md`](../../docs/MOTEURS.md). Les presets ne sont pas mesurés.

En ligne de commande : `orbit_run.py`, `orbit_mesh.py`, `colmap_export.py` et `artifixer_run.py` (`--help`). `--simuler` écrit le guide et le workflow sans appeler ComfyUI.

**ArtiFixer** demande Docker avec GPU NVIDIA et un clone `--recurse-submodules` du [dépôt](https://github.com/nv-tlabs/ArtiFixer). Une image sur six (réglable) et la photo servent d’ancres ; hormis la photo elles sont **générées** et ArtiFixer les tient pour vraies.

## Orbite réparée puis réoptimisation (expérimental)

```powershell
python orbit_refine.py rendu 000000.ply Q:\essai\orbite --focale 3200 --taille 3000x4000 --angle 30
# réparer Q:\essai\orbite\frames avec un modèle vidéo (ComfyUI), mêmes noms de fichiers dans Q:\essai\reparees
python orbit_refine.py optimiser 000000.ply Q:\essai\orbite Q:\essai\resultat --reparees Q:\essai\reparees --photo photo.jpg
```

**Sujet seul** : `python subject_mask.py <job> --output Q:\essai\masque --revision <commit>` (détourage Sapiens2), puis `rendu ... --masque Q:\essai\masque\mask.png`. Les splats hors du masque, ou nettement derrière le sujet, sont retirés (`sujet.ply`, repris par `optimiser`). Le fond des images rendues est noir.

**CrossView Warp (option)** : `rendu ... --crossview` écrit `crossview.json`. Coller `keyframes` et `hfov` dans le nœud [CrossViewWarp](https://github.com/cseti007/ComfyUI-CrossViewWarp) (LoRA pour LTX 2.3 ou MiniMax H3 Ref2VA), avec la photo répétée sur le même nombre d’images et le masque du sujet en `pivot_mask`. La vidéo générée est alors à réparer avec les caméras de `cameras.json` ; le nœud estime sa propre géométrie, donc contrôler l’alignement sur les rendus avant d’optimiser.

**Workflow ComfyUI** : [`comfy/orbit_h3_union2.json`](comfy/orbit_h3_union2.json) (format API, à glisser dans ComfyUI) — MiniMax H3 `ref2va`, ControlNet Union 2.0 en guide gris, photo en image 0, interrupteurs **Turbo**, **CrossView**, **RefMod**, **Agrandissement latent H3** (seconde passe, 1,5×) et **Kandinsky VSR 2×**, tous éteints par défaut. Entrées validées par ComfyUI sur CPU avec des modèles factices ; **aucune génération exécutée**.

1. `rendu ... --largeur 576 --images 39 --crossview`, puis copier le dossier en `ComfyUI/input/orbite` et la photo en `ComfyUI/input/photo.png`.
2. Reporter la hauteur de `cameras.json` (`size`) dans le nœud Hauteur ; avec un autre nombre d’images ou d’autres angles, recoller `keyframes`.
3. Extensions : [VideoHelperSuite](https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite), [MiniMaxH3Mod](https://github.com/Luisacaotica/ComfyUI-MiniMaxH3Mod), [CrossViewWarp](https://github.com/cseti007/ComfyUI-CrossViewWarp). ComfyUI contrôle aussi la voie éteinte : les fichiers de toutes les options doivent être présents (LoRA CrossView, MoGe, `minimax_h3_latent_upscaler_3d_v1_bf16`, paquet Kandinsky).
4. RefMod : créer le fichier avec `extract_mod.py` de l’extension (`--mode encode --concept-type identity --max-tokens 2048`, sans la photo témoin), le choisir dans `mod_1`, puis activer l’option.
5. Agrandissements : extension [Kandinsky6 SR](https://github.com/kandinskylab/kandinsky-video-sr) et ses trois fichiers (environ 17,5 Go). Sous Windows, resélectionner les fichiers Kandinsky dans les trois nœuds (séparateur de chemin). Le facteur latent change la taille, pas le nombre d’images ; Kandinsky en ajoute 8 puis les retire.
6. Turbo : [`minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors`](https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors) (1,82 Go) dans `models/loras`. 4 étapes au lieu de 20 (coupure de la passe latente à 2 au lieu de 10), comme le gabarit ComfyUI « Fun ControlNet Union » ; celui-ci utilise le ControlNet 1.0, l’association avec le 2.0, CrossView ou RefMod n’est pas essayée. En ligne de commande : `--turbo` ; dans le menu : case *Turbo*.
6. `optimiser` utilise chaque image à sa propre taille et la photo jusqu’à `--photo-max` (2048 de grand côté par défaut).
7. `optimiser ... --reparees ComfyUI/output/orbite_reparee` accepte directement les images enregistrées (vider ce dossier entre deux essais).

La première image est la vue source ; les caméras sont dans `cameras.json` et ne sont pas réestimées. La photo d’origine pèse la moitié des pas (`--part-photos`). Aucun splat n’est ajouté : un grand trou ne se comble pas. `--temoin IMAGE CAMERA.json` (vraie photo d’un autre angle, caméra connue dans le même repère) est le seul contrôle qui permet de dire « meilleur » ; sans lui le rapport indique `non_verifie`. Testé sur CPU avec un rasteriseur de remplacement : ni gsplat, ni modèle vidéo, ni PLY réel.
