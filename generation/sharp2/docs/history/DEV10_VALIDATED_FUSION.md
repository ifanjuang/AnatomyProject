# Sharp2 0.3.0-dev10.3 — Validated Synthetic Fusion

This release completes the conservative Dev10 synthetic-view path from an existing ComfyUI/MiniMax video to a non-destructive Gaussian fusion candidate.

## Pipeline

1. `keyframe_analyzer.py` extracts native video frames and performs CPU appearance screening.
2. `two_pass_selector.py` retains at most 12 candidates for VGGT-Omega and at most 4 final synthetic candidates. The 4-view limit is a cap, not a target.
3. `vggt_worker.py` is a persistent localhost worker. Exact inference results are content-addressed by image bytes, checkpoint SHA, worker/backend revision and preprocessing parameters.
4. VGGT camera intrinsics are mapped back through the upstream center-crop / resize / common-padding transform before being used as the candidate Sharp2 focal. Sharp2 rejects substantially off-centre or anisotropic camera estimates because its current reconstruction camera is centred and square-pixel.
5. `roma_worker.py` is a persistent localhost RoMa-Omega worker. The default controller runs `fast` first and only escalates a borderline rejection to `precise`. Exact pair results are cached.
6. RoMa is used as a dense validation and mask-transfer engine, not as a second camera authority. Robust MAGSAC fundamental fitting, inlier ratio and spatial coverage gate each candidate.
7. Only RoMa-accepted frames are reconstructed with DP2 + Direct GS. SAM automatic segments are now retained in the semantic artifact.
8. The authoritative subject mask from the real view is transferred to each synthetic view through the RoMa reverse warp. SAM may expand that seed only when an automatic segment overlaps the verified seed strongly enough. Background-like giant segments are rejected.
9. `pose_scale.py` recovers the VGGT translation scale from RoMa correspondences plus DP2 metric anchor depth. Candidate DP2 depth is an independent acceptance check. VGGT depth is never treated as metric.
10. `progressive_fusion.py` performs transactional fusion. The base PLY remains untouched and is copied as a value-identical prefix of `master.ply`. Synthetic points must pass subject footprint, clip, local confidence and depth/visibility gates. Free-space contradictions are rejected. Consistent duplicates are skipped. Unsupported novel surfaces are written to `hypothesis.ply`, not silently inserted in the master.

## GPU residency

VGGT-Omega and RoMa-Omega workers implement `/load` and `/offload`. The controller offloads RoMa while VGGT is active, offloads VGGT before RoMa, then offloads RoMa before DP2 candidate reconstruction. `--start-offloaded` is available on both workers. This retains process/model state in host RAM while releasing CUDA allocations between heavy stages.

No claim is made that simultaneous model residency is safe on a 24 GiB GPU. Measure it on the target RTX 4090.

## Start the workers

VGGT-Omega:

```powershell
python vggt_worker.py `
  --checkpoint "Q:\Models\VGGT-Omega-1B-512\vggt_omega_1b_512.pt" `
  --precision fp32 `
  --port 8790
```

RoMa-Omega can be started offloaded so VGGT owns the GPU first:

```powershell
python roma_worker.py `
  --port 8791 `
  --setting fast `
  --start-offloaded
```

For deterministic internal deployment, prefer a local RoMa checkpoint via `--weights` instead of the default upstream auto-download.

## Run the complete synthetic completion

The anchor must be an already completed single-image Sharp2 job with DP2 depth and a PLY. Supply an authoritative subject mask. The source video may be supplied directly or resolved from a Generator Bridge report.

```powershell
python synthetic_completion.py `
  "Q:\scene\anchor_Sharp2\<job>" `
  "Q:\scene\subject.png" `
  "Q:\scene\completion-run" `
  --video "Q:\scene\orbit.mp4" `
  --cache "Q:\GS_Tools\Sharp2\cache" `
  --candidate-model h `
  --view-limit 4
```

Or:

```powershell
python synthetic_completion.py `
  "Q:\scene\anchor_Sharp2\<job>" `
  "Q:\scene\subject.png" `
  "Q:\scene\completion-run" `
  --generator-report "Q:\scene\generated\generator-report.json" `
  --cache "Q:\GS_Tools\Sharp2\cache"
```

Outputs include `pass1.json`, `pass2.json`, `validated_views.json`, per-view RoMa and metric-pose reports, candidate Sharp2 jobs, `fusion-manifest.json`, `runtime-graph.json`, `completion-report.json`, and when at least one view passes all gates, `fusion/master.ply`, optional `fusion/hypothesis.ply`, and `fusion/provenance.json`.

## Cache safety

Generation, VGGT and RoMa use content-addressed caches. VGGT keys include input content hashes, checkpoint SHA, preprocessing parameters and backend revision. RoMa keys include both image content hashes, model weights identity, setting/sampling parameters and backend revision. Candidate Sharp2 jobs continue to use the existing DP2/semantic/Direct-GS caches.

## What is deliberately not done

- The exact MiniMax H3 Orbit workflow JSON is not bundled because its actual API-format JSON and node IDs are not present in the current Sharp2 sources. `Generator Bridge` therefore remains binding-driven rather than guessing node IDs.
- No synthetic view is trusted merely because MiniMax, VGGT or RoMa produced it.
- VGGT depth is not converted into metric depth.
- The master PLY is not a naive concatenation of candidate PLYs.
- Unsupported novel surfaces are not treated as verified geometry.
- There is no full multiview gsplat geometry/densification optimization in this release. The current final step is conservative fusion. A future optimizer must preserve the same base lock, subject/clip constraints and replay/rollback gates and requires real GPU/render validation before activation.
- The current Sharp2 camera model remains centred pinhole with one focal. Candidates with materially shifted principal points or fx/fy anisotropy are rejected rather than approximated silently.

## Validation performed for this release

CPU unit/integration suite: 155 tests passed. `compileall` and ZIP integrity are checked at packaging time.

Not performed in this environment: real VGGT-Omega checkpoint inference, real RoMa-Omega inference, ComfyUI H3 generation, DP2 H candidate reconstruction, gsplat rendering, RTX 4090 peak-VRAM benchmark, or LichtFeld visual/import validation. These are release gates, not assumed successes.
