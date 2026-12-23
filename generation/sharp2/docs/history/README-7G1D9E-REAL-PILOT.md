# Sharp2 7G.1D.9E — real binding pilot, before 9F

Base: source archive supplied after Windows qualification, HEAD `500b62d4b60699a343d1e00bb26a2fa5428ffc13`, SHA256 `017b454f2eaaffc206fdbcc57a5e7d0719204f57e4783e88920707be75871876`. The user's clean Windows suite had 1007 passes / 5 skips / 0 failures; the four synthetic modes matched the reference. No Windows, CUDA or external neural model execution is claimed for this patch. All three new entrypoints are optional; no production defaults, PLY readers, renderer, package versions, UV0, 9F or other repositories are modified.

## What the pilot does

- `qualify_real_binding.py inventory` records original file hashes, EXIF orientation/focal hypotheses and group membership, identifies exact path-associated jobs and known data artifacts across multiple roots, records missing roots and model checkout candidates. It avoids traversing worker environments, symlinks and junctions. Identical images within a group are not independent views; cross-group duplicates are reported but not removed from unrelated monocular comparisons. No identity recognition or inferred grouping.
- `prepare_9e_views.py` reuses a single existing job only if its cached native RGB exactly matches the current upright photograph and the auto-focal policy matches. An explicitly chosen `--job VIEW_ID PATH` can use a calibrated focal instead. Ambiguity is reported, not silently resolved. The existing `hd_context.prepare` validates the sealed cache and native reference; the optional `--create-r0` uses the existing Sharp2 engine to create an independent still when no reusable job is found. The engine may fetch its existing checkpoints if absent. No dependency installation. No inter-image camera sharing or inference across a group.
- `prepare_9e_binding.py` packs sealed HD DP2, signed camera normals, mask and independently supplied semantic region labels; optionally uses the already-qualified Sapiens or normal-gated hybrid depth variant from `qualify_hd_anatomy.py`, only with accepted relative scale and matching seals. The RDF adapter uses the existing `facial_replay.replay` and `canonical_topology.match` with an explicit same-template UV/region resource and scale. `scale-report` proposes a *uniform* relative scale from common visible depth and checks spatially disjoint tiles; it does not apply the scale, measure anatomical truth, or fix pose/camera. The `manifest` command chooses an exact sealed native or metric PLY. Native SHARP and DP2/Sapiens may disagree in scale; rejection is legitimate. Source cameras are frozen per view.
- `qualify_real_binding.py bind` builds the existing 14-array binding contract from actual PLY geometry (WXYZ quaternion and log-scales), independently supplied aligned depth/normals, semantic support and a same-control-point posed/canonical mesh. It does not fabricate unseen points. It filters by depth proximity and strict interpolation, uses a conservative projected 3.5-sigma XYZ-box footprint guard and deterministic region-stratified sampling. Existing exact registration limits the pilot to `min(max_points, 20,000,000 / face_count)` selected rows. This is a conservative bounded sample, not full-HD coverage; false-negative boundary rejection is possible. Original PLY row IDs are saved as `ply_source_row`, separate from local `source_row`. Four modes use the same frozen inputs and call the existing canonical implementation. Rejected sampled rows must be unchanged, accepted covariances positive definite, common accepted transports equal across modes. Reports distinguish lack of any accepted row from completion of a diagnostic. Nothing is rendered as a mixed-frame asset or published into production.
- `compare-views` checks the mode artifact hashes, unique observation RGBs, common UV/control-point face namespace (including corner order and winding), and explicit primary/fit/holdout roles. It compares sampled face coverage only, not canonical point matches, independent geometry truth or texture coverage. Differing canonical geometry is reported and never averaged. At least two fitting views are required if a holdout is specified. Holdouts are not counted in fitting coverage. Separate groups never share identity parameters. Multi-photo joint fitting and fusion are not implemented in this patch.

## Local workflow (PowerShell)

Run from `Q:\GS_Tools\Sharp2`, with the existing validated worker and CUDA initialization.

```powershell
$env:SHARP2_WORKER_PROFILE = 'legacy'
. .\worker-env.ps1
. .\cuda-env.ps1
$worker = $Sharp2Python
& $worker -m pytest -q test_qualify_real_binding.py test_prepare_9e_binding.py test_prepare_9e_views.py test_multiface_support.py test_9e_hardening.py test_facial_transport_9e.py test_hd_anatomy.py test_canonical_topology.py test_canonical_uv_reference.py test_shared_identity.py
```

Inventory all five groups, but first qualify each single photo independently:

```powershell
$root = "Q:\Outputs\Sharp2_9E_qualification\real-$(Get-Date -Format yyyyMMdd-HHmmss-fff)"
$composite = 'Q:\Inputs\crop_composite_crop_1786556899104.png'
if (!(Test-Path -LiteralPath $composite)) { $composite = 'Q:\Inputs\composite_example.png' }
& $worker .\qualify_real_binding.py inventory `
    --group SubjectA_mono 'Q:\Inputs\SubjectA\portrait_a.jpg' `
    --group SubjectB_mono 'Q:\Inputs\SubjectB\portrait_b_crop.jpg' `
    --group Composite_mono $composite `
    --group GroupC 'Q:\Inputs\multi\GroupC' `
    --group SubjectB 'Q:\Inputs\multi\SubjectB' `
    --scan 'Q:\Outputs' `
    --scan 'Q:\Guidance' `
    --scan 'Q:\GS_Tools\Sharp2\validation_reports' `
    --scan 'Q:\GS_Tools\Sharp2_backup261210\validation_reports' `
    --tools 'Q:\GS_Tools' `
    --tools 'Q:\GS_Tools\Sharp2\sources' `
    --tools 'Q:\GS_Tools\Sharp2_backup261210\sources' `
    --output "$root\inventory"
```

Review `inventory.json` before running inference, particularly missing folders, input photos versus masks/thumbnails, duplicate hashes, and existing camera candidates. The three monocular groups are unrelated qualification cases, never combine them. The composite remains a camera diagnostic if its image is not a single central projection. For SubjectA, keep a separate verified physical-focal condition rather than replacing auto-focal; use `--job` to select the corresponding previously qualified job. The auto-focal case does not certify focal or metric scale.

```powershell
& $worker .\prepare_9e_views.py "$root\inventory\inventory.json" `
    --group SubjectA_mono --group SubjectB_mono --group Composite_mono `
    --output "$root\mono-contexts" --create-r0
```

`--create-r0` is optional: without it, only reusable jobs are prepared. If an existing job is ambiguous, rerun with a fresh output and `--job VIEW_ID EXACT_JOB_PATH`. Return `prepared-views.json` and `inventory.json`. Once the mono binding pilot is qualified, prepare each multi-photo group separately, with the same per-view policy, e.g. `--group GroupC --output "$root\louan-contexts" --create-r0`, then `--group SubjectB --output "$root\subject_b-contexts" --create-r0`. Select primary/fit/holdout only after checking filenames, content, camera, occlusion, pose and appearance; no identity verification implied. Do not mix independent sessions or composited images as calibrated rigid views.

## Binding input preparation

Use `README-7G1D.md` for exact HD DP2/matting/normals commands, optional Sapiens pointmap and qualified variant; use `README-7G1D9E-final.md` for pinned RDF native export. They require the actual installed external models, trusted assets and explicitly verified normal conventions. The following variables refer to real prepared files; they are not generated automatically by the inventory:

- `$ctx`: prepared HD context directory.
- `$dp`, `$norm`, `$mask`: directories from `hd_evidence.py`, each containing `report.json` and `evidence.npz`.
- `$regions`: independently qualified NPZ with `image_sha256`, `K`, integer `region[H,W]`, boolean `allowed[H,W]`, scalar `region_namespace`.
- `$rdf`: sealed native RealDenseFace export for this exact context RGB.
- `$template`: NPZ using the same FLAME assets and known control-point order, with `flame_assets_sha256`, `faces`, `corner_uv[F,3,2]`, integer `face_region[F]`, boolean `face_allowed[F]`, scalar `region_namespace` equal to observation. UV seams preserved per corner; no unwrapping from pointmap. The region namespace must have independently assigned semantics, not IDs inferred from the nearest face. No automatic cross-model FLAME/MHR equivalence.
- `$work`: new independent result parent, not within source job, model or evidence directories. `$scale`, `$tol`: explicitly approved relative scale and absolute depth tolerance in declared common units; no universal numeric default.

```powershell
& $worker .\prepare_9e_binding.py observation $ctx --depth $dp --normals $norm --mask $mask --regions $regions --output "$work\obs"
# Optional alternative: add --anatomy-variant PATH_TO_QUALIFIED_NORMAL_GATED_VARIANT --depth-mode hybrid
& $worker .\prepare_9e_binding.py mesh-rdf $ctx $rdf --template $template --scale 1 --alignment-note 'Native replay; scale not yet qualified' --output "$work\mesh-initial"
& $worker .\prepare_9e_binding.py scale-report --observation "$work\obs\observation.npz" --mesh "$work\mesh-initial\mesh.npz" --output "$work\scale-report.json"
# Inspect spatial holdout and regional residuals before choosing $scale; reject mismatch.
& $worker .\prepare_9e_binding.py mesh-rdf $ctx $rdf --template $template --scale $scale --alignment-note 'Reviewed relative scale and camera agreement' --output "$work\mesh-aligned"
& $worker .\prepare_9e_binding.py manifest $ctx --observation "$work\obs\observation.npz" --mesh "$work\mesh-aligned\mesh.npz" --geometry metric --depth-tol $tol --units 'common estimated camera depth units, not certified metres' --alignment 'reviewed alignment' --output "$work\manifest.json"
& $worker .\qualify_real_binding.py bind "$work\manifest.json" --output "$work\comparison" --max-points 4096
```

If native RDF K differs from Sharp2 K, report the discrepancy and qualify explicit alignment or fixed-FOV inference; do not overwrite K. If using another backend (Pixel3DMM/MHR), the same `bind` input contract works with an explicit aligned mesh NPZ providing the seven geometry arrays (`vertices_camera`, `faces_camera`, `face_region`, `face_allowed`, `canonical_vertices`, `canonical_faces`, `canonical_corner_uv`), image hash, K and region namespace. No such exporter or cross-template fitting is assumed ready. If only raw param predictions are available, 9E remains blocked.

Once each view has a `comparison.json` and sealed mode files, compare two or more views of one declared group with `qualify_real_binding.py compare-views --group GROUP --primary ID --view ID RESULT_DIR --view ID RESULT_DIR --output NEW_JSON`; add third view with `--holdout ID` if available. This is diagnostic only. Numerical equality in accepted affine transports does not mean improved anatomy. Independent visual review, reprojection, per-region disagreement and real model availability remain closure gates. No 9F started.

## Local validation of this patch

Actual code from supplied source archive; 15 new tests passed, 119 targeted tests passed (including new tests), CPU Linux, Python 3.13, Torch 2.10.0+cpu, NumPy 2.3.5, SciPy 1.17.0. Test fixtures generate synthetic observations/PLYs, use existing HD seal/replay and real canonical math, and verify mismatches, scale report, source row preservation, ROI guard, groups, exact source RGB, duplicate views and holdout behavior. Five pre-existing TorchScript warnings in the targeted suite. No Windows/native models/GPU execution or full newly patched regression suite yet. Only new files; apply against the actual Windows Git history rather than a fabricated replacement history.
