# Historique Sharp2

Notes datées, conservées telles quelles : elles décrivent l’état du moteur à leur date, pas l’état courant.
Les commandes qu’elles citent se lancent depuis `generation/sharp2`. Les manifestes de `dependencies/` gardent les chemins d’origine de l’import.

État courant : [README du moteur](../../README.md) · [clôture 9E](../../../../docs/9E_CLOSURE.md) · [roadmap](../../../../ROADMAP.md)

Journaux de tests CPU : [`tests/`](tests) · mesures et rapports : [`results/`](results)

## Qualification 7G

- [README-7G1A](README-7G1A.md) : Sharp2 Dev14.23.7G.1A — camera qualification
- [README-7G1B](README-7G1B.md) : Sharp2 Dev14.23.7G.1B — layer and body evidence (experimental)
- [README-7G1C](README-7G1C.md) : Sharp2 Dev14.23.7G.1C — anatomy-first relief diagnostic
- [README-7G1D1](README-7G1D1.md) : Sharp2 Dev14.23.7G.1D.1 — subject-relative relief
- [README-7G1D2](README-7G1D2.md) : Sharp2 Dev14.23.7G.1D.2 — independent direct anatomy RGB reference
- [README-7G1D3](README-7G1D3.md) : Sharp2 Dev14.23.7G.1D.3 — selective shrink and replace
- [README-7G1D4](README-7G1D4.md) : Sharp2 Dev14.23.7G.1D.4 — Subject-only fidelity control
- [README-7G1D5](README-7G1D5.md) : Sharp2 Dev14.23.7G.1D.5 — Native Photographic UV
- [README-7G1D6](README-7G1D6.md) : Sharp2 Dev14.23.7G.1D.6 — screened geometry and photographic UV
- [README-7G1D7](README-7G1D7.md) : Sharp2 Dev14.23.7G.1D.7 — native texture exchange for UE5
- [README-7G1D8](README-7G1D8.md) : Sharp2 Dev14.23.7G.1D.8 — Master Asset and canonical UV contract
- [README-7G1D9A](README-7G1D9A.md) : Sharp2 Dev14.23.7G.1D.9A — Canonical topology and UV interoperability
- [README-7G1D9B](README-7G1D9B.md) : Sharp2 Dev14.23.7G.1D.9B — Observed UV baking reference
- [README-7G1D9C](README-7G1D9C.md) : Sharp2 7G.1D.9C — Multi-photo canonical observation accumulator
- [README-7G1D9D](README-7G1D9D.md) : Sharp2 7G.1D.9D — Optional shared-identity qualification
- [README-7G1D9E1](README-7G1D9E1.md) : Sharp2 7G.1D.9E.1A — Facial evidence import
- [README-7G1D9E-AUDIT](README-7G1D9E-AUDIT.md) : Sharp2 7G.1D.9E — audit and hardening
- [README-7G1D9E-EVIDENCE-BATCH](README-7G1D9E-EVIDENCE-BATCH.md) : Sharp2 9E — independent HD evidence
- [README-7G1D9E-MULTIFACE](README-7G1D9E-MULTIFACE.md) : Sharp2 7G.1D.9E — multiface support hardening
- [README-7G1D9E-REAL-PILOT](README-7G1D9E-REAL-PILOT.md) : Sharp2 7G.1D.9E — real binding pilot, before 9F
- [README-7G1D9E-final](README-7G1D9E-final.md) : Sharp2 7G.1D.9E — reference implementation checkpoint
- [README-7G1D](README-7G1D.md) : Sharp2 Dev14.23.7G.1D — native HD evidence
- [README-7G](README-7G.md) : Sharp2 Dev14.23.7G — local qualification candidate

## Dev11 à Dev14

- [DEV11_6_INTEGRATION](DEV11_6_INTEGRATION.md) : Dev11.6 — optional SplatReg orchestration
- [DEV11_7_METRIC_GRAPH](DEV11_7_METRIC_GRAPH.md) : Dev11.7 — experimental metric pose graph audit
- [DEV11_8_HANDOFF](DEV11_8_HANDOFF.md) : Dev11.8: CPU helpers for rigid standard 3DGS vertex transforms (wxyz, unchanged log scales, …
- [DEV11_9_WEIGHTED_GRAPH](DEV11_9_WEIGHTED_GRAPH.md) : Dev11.9
- [DEV11_GEOMETRY_CONTRACT](DEV11_GEOMETRY_CONTRACT.md) : Dev11.4 — Verified focal / scale contract
- [DEV11_MULTIVIEW_LIGHTFIELD](DEV11_MULTIVIEW_LIGHTFIELD.md) : Sharp2 Dev11 — Few-view Multiview / LichtFeld core
- [DEV11_SPLATREG_REFINE](DEV11_SPLATREG_REFINE.md) : Sharp2 Dev11.5 — Guarded SplatReg + final REFINE candidate
- [DEV11_STAGED_GS_HANDOFF](DEV11_STAGED_GS_HANDOFF.md) : Dev11.1 — Staged Generate and GS handoff
- [DEV12_0_SH_ROTATION](DEV12_0_SH_ROTATION.md) : Dev12.0 — SH rotation and standalone PLY candidate
- [DEV12_1_TRANSACTION](DEV12_1_TRANSACTION.md) : Dev12.1
- [DEV12_2_REAL_VIEW_FUSION](DEV12_2_REAL_VIEW_FUSION.md) : Dev12.2 — Real-view selection
- [DEV12_3_METRIC_CANDIDATE](DEV12_3_METRIC_CANDIDATE.md) : Dev12.3 — Metric candidate export
- [DEV12_4_DEDUP](DEV12_4_DEDUP.md) : Dev12.4 — conservative spatial deduplication
- [DEV12_5_METRIC_EXPORT](DEV12_5_METRIC_EXPORT.md) : Dev12.5
- [DEV13_0_METRIC_SEED](DEV13_0_METRIC_SEED.md) : Dev13.0 partial integration: metric manifest validates depth and image dimensions and publishes …
- [DEV13_1_INTEGRATION](DEV13_1_INTEGRATION.md) : Dev13.1
- [DEV14_1_HUMAN](DEV14_1_HUMAN.md) : Dev14.1 — Human depth pilot
- [DEV14_2_POINTMAP](DEV14_2_POINTMAP.md) : Dev14.2 — explicit pointmap bridge
- [DEV14_6_HUMAN_GEOMETRY](DEV14_6_HUMAN_GEOMETRY.md) : Enhanced still images only. Optional aligned normals in guidance NPZ: HxWx3 camera XYZ, …
- [DEV14_10_HUMAN_GUARD](DEV14_10_HUMAN_GUARD.md) : Dev14.10 — Human Guard (partial closure)
- [DEV14_11_LAYER_AUDIT](DEV14_11_LAYER_AUDIT.md) : Dev14.11 — Layer audit contract
- [DEV14_12_COVARIANCE](DEV14_12_COVARIANCE.md) : dev14.12 — guarded covariance transport
- [DEV14_13_CAMERA_CONTRACT](DEV14_13_CAMERA_CONTRACT.md) : dev14.13 — camera contract
- [DEV14_14_FOOTPRINT_GUARD](DEV14_14_FOOTPRINT_GUARD.md) : Explicit provenance helper accepts only caller-verified LHW or HWL layout. No native adapter is yet …
- [DEV14_15_PLANAR_GUARD](DEV14_15_PLANAR_GUARD.md) : Opt-in footprint_plane.inspect_planar preserves the legacy footprint_guard API. It fits affine …
- [DEV14_16_1_OVERLAP](DEV14_16_1_OVERLAP.md) : dev14.16.1 — conservative multiscale neighborhood
- [DEV14_16_2_NATIVE_GRID](DEV14_16_2_NATIVE_GRID.md) : Explicit native raster index supporting LHW/HWL, sparse filtered/reordered roots and cross-layer …
- [DEV14_16_NEIGHBORHOOD](DEV14_16_NEIGHBORHOOD.md) : dev14.16 — candidate neighborhood and lineage
- [DEV14_17_1_TRANSPORT](DEV14_17_1_TRANSPORT.md) : Opt-in engine mode --human-method ray-covariance (enhanced human guidance). Uses the same guarded …
- [DEV14_17_GUARDED_RAY](DEV14_17_GUARDED_RAY.md) : dev14.17 — integrated guarded ray correction
- [DEV14_18_1_MONOTONE](DEV14_18_1_MONOTONE.md) : The existing shared ray warp is monotone: for log-depth t, its derivative is bounded by 1 ± …
- [DEV14_18_2_RASTER](DEV14_18_2_RASTER.md) : Shared lazy RasterBackend used by direct/surface refinement and GPU probe. Explicit signature …
- [DEV14_18_3_INTEGRATION](DEV14_18_3_INTEGRATION.md) : Dev14.18.3 — Transaction Integration
- [DEV14_18_3_RESIDENT_VISIBILITY](DEV14_18_3_RESIDENT_VISIBILITY.md) : Dev14.18.3 — Resident Raster & Visibility
- [DEV14_18_3_RUNNER](DEV14_18_3_RUNNER.md) : Transaction runner pilot
- [DEV14_18_3_STORE](DEV14_18_3_STORE.md) : CPU pilot: GaussianStore validates physical scales, wxyz unit quaternions, linear opacity and …
- [DEV14_18_3_TRANSACTION](DEV14_18_3_TRANSACTION.md) : Dev14.18.3 — transaction core pilot
- [DEV14_18_ANALYTIC](DEV14_18_ANALYTIC.md) : Analytic derivative of the same bilinear guarded ray field, including normalized support, clipped …
- [DEV14_19_1_NORMAL_EVIDENCE](DEV14_19_1_NORMAL_EVIDENCE.md) : Dev14.19.1 — Surface & Normal Evidence
- [DEV14_19_2_GPU_NEIGHBORHOOD](DEV14_19_2_GPU_NEIGHBORHOOD.md) : Dev14.19.2 — GPU anisotropic neighborhood pilot
- [DEV14_19_CONFIDENCE](DEV14_19_CONFIDENCE.md) : Dev14.19 — GPU footprint confidence pilot
- [DEV14_20_1_CAMERA_INPUT](DEV14_20_1_CAMERA_INPUT.md) : Dev14.20.1 — Camera input contract
- [DEV14_20_2_SOURCE_ADAPTERS](DEV14_20_2_SOURCE_ADAPTERS.md) : Dev14.20.2 — Source adapters (pilot, 2026-12-04)
- [DEV14_20_3_1_LOCAL_ADMISSION](DEV14_20_3_1_LOCAL_ADMISSION.md) : Dev14.20.3.1 — Local admission and comparable depth evidence
- [DEV14_20_3_CROSS_SOURCE](DEV14_20_3_CROSS_SOURCE.md) : Dev14.20.3 — Cross-source calibration and validation
- [DEV14_20_4_SAMPLER_SCREENED](DEV14_20_4_SAMPLER_SCREENED.md) : Dev14.20.4 — native sampler / screened fusion pilot
- [DEV14_20_5_GRAPH_MULTIGRID](DEV14_20_5_GRAPH_MULTIGRID.md) : Dev14.20.5 — Graph multigrid preconditioning
- [DEV14_20_6_ENHANCED_TRANSACTION](DEV14_20_6_ENHANCED_TRANSACTION.md) : Dev14.20.6 — Enhanced ray transaction pilot
- [DEV14_20_MULTIBAND](DEV14_20_MULTIBAND.md) : Dev14.20 — multiband depth / normal fusion pilot
- [DEV14_21_1_TENSOR_TRANSPORT](DEV14_21_1_TENSOR_TRANSPORT.md) : Dev14.21.1 — Device-native hybrid transport
- [DEV14_21_HYBRID_TRANSPORT](DEV14_21_HYBRID_TRANSPORT.md) : Dev14.21 — Hybrid Gaussian transport (CPU reference)
- [DEV14_22_1_CHILD_NORMALS](DEV14_22_1_CHILD_NORMALS.md) : Dev14.22.1 — Moment-constrained child orientation
- [DEV14_22_2_ADAPTIVE_PLACEMENT](DEV14_22_2_ADAPTIVE_PLACEMENT.md) : Dev14.22.2 — Curvature-guided placement pilot
- [DEV14_22_3_MULTISOURCE_DETAIL](DEV14_22_3_MULTISOURCE_DETAIL.md) : Dev14.22.3 — Multisource detail pilot
- [DEV14_22_4_CONTEXTUAL_DENSITY](DEV14_22_4_CONTEXTUAL_DENSITY.md) : Dev14.22.4 — contextual density and selective color proposals
- [DEV14_22_5_DIRECT_COLOR](DEV14_22_5_DIRECT_COLOR.md) : Dev14.22.5 — Matrix-free bounded color solver
- [DEV14_22_6_LOSS_AWARE_TOPOLOGY](DEV14_22_6_LOSS_AWARE_TOPOLOGY.md) : Dev14.22.6 — Loss-aware local topology (opt-in)
- [DEV14_22_7_GSPLAT_MIGRATION](DEV14_22_7_GSPLAT_MIGRATION.md) : Dev14.22.7 — gsplat 1.6 migration
- [DEV14_22_8_UPSTREAM_AUDIT](DEV14_22_8_UPSTREAM_AUDIT.md) : Dev14.22.8 — upstream audit & dependency contracts (2026-12-05)
- [DEV14_22_9_CACHED_COLOR](DEV14_22_9_CACHED_COLOR.md) : Dev14.22.9 — Cached local color solver (experimental)
- [DEV14_22_10_LOCAL_GEOMETRY](DEV14_22_10_LOCAL_GEOMETRY.md) : Dev14.22.10 — Bounded local geometry pilot
- [DEV14_22_TOPOLOGY_PILOT](DEV14_22_TOPOLOGY_PILOT.md) : Dev14.22 — Transactional topology pilot
- [DEV14_23_1_LOCAL_LM](DEV14_23_1_LOCAL_LM.md) : Dev14.23.1 — Bounded local LM proposals
- [DEV14_23_2_VR_ASSET](DEV14_23_2_VR_ASSET.md) : Dev14.23.2 — VR asset contract pilot
- [DEV14_23_4_VIEWER_MENU](DEV14_23_4_VIEWER_MENU.md) : Dev14.23.4 — menu et handoff viewer
- [DEV14_23_5_VIEWER_MANAGER](DEV14_23_5_VIEWER_MANAGER.md) : Dev14.23.5 — viewer convergence
- [DEV14_23_6A_RESEARCH](DEV14_23_6A_RESEARCH.md) : Dev14.23.6A — source audit and MoGe-3 native evidence boundary
- [DEV14_23_6B_GEOMETRY_EVIDENCE](DEV14_23_6B_GEOMETRY_EVIDENCE.md) : Dev14.23.6B — aligned multi-source geometry evidence
- [DEV14_23_6C_LOCAL_TEST](DEV14_23_6C_LOCAL_TEST.md) : Dev14.23.6C — R0/R1 multisource et qualification locale
- [DEV14_23_6_MULTISOURCE_DESIGN](DEV14_23_6_MULTISOURCE_DESIGN.md) : Proposed next stage: admitted multisource Enhanced
- [DEV14_23_7A_METRIC_GRADE](DEV14_23_7A_METRIC_GRADE.md) : Dev14.23.7A — Corrected SHARP metric grade and native reference
- [DEV14_23_7BC_NATIVE_REPLAY_SPATIAL](DEV14_23_7BC_NATIVE_REPLAY_SPATIAL.md) : Dev14.23.7B/C.0 — Native replay and sealed spatial comparison
- [DEV14_23_7C1_NATIVE_SPATIAL](DEV14_23_7C1_NATIVE_SPATIAL.md) : Dev14.23.7C.1 — native raster evidence (opt-in)
- [DEV14_23_7D_1_OCCLUSION](DEV14_23_7D_1_OCCLUSION.md) : Dev14.23.7D.1 — transaction hardening and continuity diagnostic
- [DEV14_23_7D_NATIVE_TRANSPORT](DEV14_23_7D_NATIVE_TRANSPORT.md) : Dev14.23.7C.2 / 7D — native visibility and candidate transport
- [DEV14_23_7E_AUDIT](DEV14_23_7E_AUDIT.md) : Dev14.23.7E — differential and continuity audit (diagnostic)
- [DEV14_23_7E_UPSTREAM_2026-12-09](DEV14_23_7E_UPSTREAM_2026-12-09.md) : Upstream review — 2026-12-09
- [DEV14_23_7F1_ORBIT](DEV14_23_7F1_ORBIT.md) : Dev14.23.7F.1 — bounded wide-angle perspective audit
- [DEV14_23_7F2_SUBJECT_RELIEF](DEV14_23_7F2_SUBJECT_RELIEF.md) : Dev14.23.7F.2 — conservative subject mask isolation and initial relief audit
- [DEV14_23_7F_FINAL](DEV14_23_7F_FINAL.md) : Dev14.23.7F — consolidated local release candidate
- [DEV14_23_7F_PERSPECTIVE](DEV14_23_7F_PERSPECTIVE.md) : Dev14.23.7F — paired perspective raster audit
- [DEV14_23_ENHANCED_NEXT](DEV14_23_ENHANCED_NEXT.md) : Dev14.23 — Enhanced native topology and CUDA 13.2 candidate

## Dev7 à Dev10

- [DEV7_MEMORY_NATIVE](DEV7_MEMORY_NATIVE.md) : Sharp2 0.3.0-dev7 — memory safety and native detail pilot
- [DEV8_SEMANTIC](DEV8_SEMANTIC.md) : dev8 — Normals & Semantic Geometry (experimental pilot)
- [DEV9_ADVANCED](DEV9_ADVANCED.md) : dev9 — Adaptive Gaussian Optimization & Advanced Fusion (pilot)
- [DEV9_RUNTIME2](DEV9_RUNTIME2.md) : Runtime2 — Reliability hotfix
- [DEV9_RUNTIME3](DEV9_RUNTIME3.md) : Runtime3 — Geometry cache pilot
- [DEV9_RUNTIME4](DEV9_RUNTIME4.md) : Runtime4 — Direct GS cache
- [DEV9_RUNTIME5](DEV9_RUNTIME5.md) : Runtime5 — enhanced SHARP cache pilot
- [DEV9_RUNTIME6](DEV9_RUNTIME6.md) : Runtime6 — shared scene maps pilot
- [DEV9_RUNTIME7](DEV9_RUNTIME7.md) : Runtime7 — independent-view batch pilot
- [DEV9_RUNTIME](DEV9_RUNTIME.md) : dev9 runtime1 — incremental safety pilot
- [DEV10_BACK_ANCHOR](DEV10_BACK_ANCHOR.md) : Sharp2 Dev10.4 — Back Anchor Control + Dual-Anchor 360
- [DEV10_CAMERA_ALIGNMENT](DEV10_CAMERA_ALIGNMENT.md) : Camera Alignment Pilot
- [DEV10_GENERATOR_BRIDGE](DEV10_GENERATOR_BRIDGE.md) : Dev10.1 — Generator Bridge (ComfyUI)
- [DEV10_KEYFRAMES](DEV10_KEYFRAMES.md) : Dev10 Keyframe Analyzer Pilot
- [DEV10_RUNTIME_CORE](DEV10_RUNTIME_CORE.md) : Sharp2 Dev10.2 — Runtime Core
- [DEV10_SYNTHETIC_PILOT](DEV10_SYNTHETIC_PILOT.md) : Synthetic view selection pilot
- [DEV10_VALIDATED_FUSION](DEV10_VALIDATED_FUSION.md) : Sharp2 0.3.0-dev10.3 — Validated Synthetic Fusion

## Correctifs et pilotes

- [RELEASE_PLAN_DEV14_22_8](RELEASE_PLAN_DEV14_22_8.md) : plan de validation arrêté à Dev14.22.8

- [DEPTH_GRADE_HOTFIX](DEPTH_GRADE_HOTFIX.md) : Depth grade diagnosis / experimental still-image profile
- [FOCAL_HOTFIX](FOCAL_HOTFIX.md) : dev4 — camera preview retention
- [GEOMETRY_GUARD](GEOMETRY_GUARD.md) : Depth collapse guard and controlled comparison
- [GS_REFRESH_HOTFIX](GS_REFRESH_HOTFIX.md) : Sharp2 dev4 — GS preview refresh
- [HD_PILOT](HD_PILOT.md) : Sharp2 0.3.0-dev3 — diagnostic et pilote HD
- [HD_REFINEMENT_DEV6](HD_REFINEMENT_DEV6.md) : Sharp2 0.3.0-dev6 — HD refinement and geometry maps
- [METADATA_HOTFIX](METADATA_HOTFIX.md) : dev6 — automatic camera metadata
- [PHOTO_BENCHMARK](PHOTO_BENCHMARK.md) : Reference photograph benchmark
- [PREVIEW_HOTFIX](PREVIEW_HOTFIX.md) : dev4 — source preview refresh
- [SAFE_EXPORT](SAFE_EXPORT.md) : Sharp2 dev2 – diagnostic safe export
- [STABILITY_HOTFIX](STABILITY_HOTFIX.md) : Dev6 – generation stability diagnostic
- [SURFACE_HD_DEV5](SURFACE_HD_DEV5.md) : Sharp2 dev5 — Surface HD (Direct GS)
- [UI_DEV4](UI_DEV4.md) : Sharp2 0.3.0-dev4 — ergonomie et suivi de génération
- [VALIDATION_HOTFIX](VALIDATION_HOTFIX.md) : Sharp2 0.3.0-dev2 — validation hotfix
- [WORKER_HOTFIX](WORKER_HOTFIX.md) : Sharp2 dev2 — external worker isolation hotfix
