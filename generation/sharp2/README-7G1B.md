# Sharp2 Dev14.23.7G.1B — layer and body evidence (experimental)

Base: `c70499a14fda7142e6cbe26a45f18707b555e061` (7G.1A). The new files are additive. No changes to the running reconstruction, its cache signatures, environment, renderer, native model weights, transport or topology. Do not copy files into a running worker; use this after the current qualification has completed.

## Objective and responsibilities

- **SAPIENS2:** preserve individual visible anatomical shape and proportions, not a generic body mesh. High-confidence visible geometry is the intended primary human reference, subject to camera and mask checks.
- **Depth Pro 2:** use native-resolution depth / perspective-derived geometric gradients and normal estimates to add supported relief and spatial detail; no texture-to-depth assumption. Keep the existing native-grid sampling, discontinuity checks, local admission, multiband and normal solver. DP2 is not a dedicated normal prediction model. High-resolution rasterization does not create new measured detail. The current 7G coarse residual policy is still experimental and is not changed here.
- **ML-SHARP:** preserve both native Gaussian layers, appearance, opacity, covariance and occlusion/appearance effects; no global flattening, layer reassignment or automatic removal. Layer number is provenance, not a physical role.
- **SAM 3D Body / MHR:** optional full-body shape, articulated structure and inferred front/back intersection cues. It is not a fourth dense depth vote. Do not replace individual face geometry, hair or clothes by the parametric template. Model-only hypotheses about hidden surfaces must remain separate from observed evidence.

Next step after qualification: on the same camera and mask, compare SAPIENS-first vs DP2-first geometry, estimate relative scale only on trusted visible regions, introduce a normal/gradient-consistent detail residual at native resolutions, then test probabilistic local inter-layer association using the MHR envelope and local visible geometry. Preserve all original SHARP attributes until a reversible candidate passes the view/coverage guards. Densification and color optimization remain downstream, not a workaround for geometric defects.

## A. SHARP two-layer diagnostic (reuse existing job, no inference)

In the Sharp2 folder, after the ongoing test is complete:

```powershell
$job = 'Q:\GS_Tools\Sharp2\validation_reports\7g-20261209-143344-9da8f9e6\subject_a_portrait_a\jobs\20261209-143409-839dec66'
.\audit-layers.ps1 -Job $job -ReportDir .\validation_reports\subject_a-layer-audit-01 -MaxPixels 1000000
```

Use a new report directory. Select the corresponding verified job for the explicit physical focal for a separate run. This diagnostic uses the sealed **native** PLY, not the Grade PLY or transported candidate. It renders full, Layer 0 alone, Layer 1 alone and contribution maps at yaw 0/±15/±30/±45, same camera and pivot. Blue is Layer 0; red is Layer 1. Isolated layers expose previously occluded splats; their standalone alpha is NOT their contribution in the full rendering. The full compositing passes instead provide true per-layer alpha feature masses, conditional log-centre-Z moments and a signed gap on jointly supported pixels. Positive gap means Layer 1's weighted centre is behind Layer 0, not a measured physical thickness. Only high-alpha pixels with at least .05 absolute mass per layer and within-layer log spread <= .05 enter the gap statistics; unknowns stay NaN. Report contains no anatomical classification or ground truth. The pivot is axis-centred median native Z (not a subject-centred crop). CUDA contract probe required on actual backend.

## B. SAM 3D Body worker (optional, independent environment)

Reviewed source pin: https://github.com/facebookresearch/sam-3d-body/tree/b5c765a0d89d789985e186d396315e7590887b94 . The official INSTALL.md uses Python 3.11. Install separately with the official instructions; do NOT upgrade Sharp2's Torch, CUDA or Python. Checkpoint access needs approval. Only trusted locally downloaded Meta checkpoints should be used (upstream uses `torch.load(..., weights_only=False)`). No downloads from these scripts. Windows/CUDA compatibility is not established; WSL2 is an option if dependencies fail. Do not run during the current GPU qualification. Body-only decoder is the initial experimental default, `--full` enables hand refinement. The source pin must be a clean checkout. Use the same exact cached PNG, an explicitly aligned grayscale subject mask and the *processed* focal in pixels, not original-image focal. The adapter supplies a centred K, with principal point `(W/2,H/2)` in upstream native convention. The camera head uses the focal in its pose/translation estimate; this is not an independent focal measurement.

In a SAM 3D Body Python environment (substitute local paths):

```powershell
$rgb = Join-Path $job 'cache\000000.png'
$mask = 'Q:\Outputs\SubjectA\subject_mask.png' # explicit mask matching this exact RGB raster, not an original-size mask
$f = (Get-Content (Join-Path $job 'native_reference\000000.json') -Raw | ConvertFrom-Json).focal_px
python sam3d_body_export.py --image $rgb --mask $mask --output Q:\Outputs\SubjectA\mhr_native.npz --source Q:\GS_Tools\sam-3d-body --checkpoint Q:\Models\sam-3d-body-dinov3\model.ckpt --mhr Q:\Models\sam-3d-body-dinov3\assets\mhr_model.pt --focal-px $f
```

Output stores mesh faces, vertices in camera coordinates (`pred_vertices + pred_cam_t`), keypoints, native parameters if provided and SHA-256 identities. The camera projection is verified against the model's own 2D keypoints (<=0.5 px max); that is an internal convention check, not an accuracy measure. No arbitrary rotation, scaling or alignment is attempted. Other camera models, off-centre crops and multiple subjects are outside this first adapter's contract.

Return to the existing Sharp2 environment for the CPU evidence audit (uses the Sharp2 dependencies):

```powershell
python audit_mhr_evidence.py $job Q:\Outputs\SubjectA\mhr_native.npz $mask --output .\validation_reports\subject_a-mhr-audit-01 --max-pixels 250000
```

Optionally add `--sapiens <aligned_prepared_npz>` from `sapiens_guidance.py`, with verified matching source digest, camera and convention. The audit rasterizes nearest and farthest mesh triangle intersections with perspective-correct interpolation, compares front depth relative to DP2/SAPIENS on the explicit mask, and saves the maps. A nearest/farthest pair is **not** a watertight signed-distance field or proof of occupancy (open mesh and overlapping limbs may produce misleading intervals). Comparisons with clothing, hair and tightly cropped portraits are particularly uncertain. No fitted scale or mesh is applied to any Gaussian. CPU work is bounded and fails rather than approximating over budget. MHR is not added as an observation to the existing fusion solver. No rig/animation publication.

## Tests and limitations

Targeted CPU: 52 passed, 3 skipped (CUDA-dependent tests). Includes real sealed-file roundtrip checks with synthetic data; the layer audit uses an injected test backend for its I/O roundtrip and an analytic CPU reference for its moment probe. No actual model inference, CUDA, or PowerShell runs in this environment. No claim of improved SubjectA fidelity before A/B comparison. No changes on GitHub, no modifications to StableSplat or UE5. The current test can continue unchanged.
