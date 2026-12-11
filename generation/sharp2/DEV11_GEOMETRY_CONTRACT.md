# Dev11.4 — Verified focal / scale contract

## Camera focal

The UI stores a native-image focal in pixels when known. Before DP2/SHARP inference, `resize_source()` scales that value by the actual width ratio of the analysis image. Depth Pro 2 receives this resized `f_px`; when supplied, Sharp2 verifies the focal returned by DP2 is equal to the requested value. If no focal is known, DP2 may estimate it. The resulting analysis focal and native-equivalent focal are written into `depth_manifest.json`.

SHARP Native does not use a synthetic 60-degree fallback anymore. It is enabled only with a known focal. A DP2 preview/result may expose an estimated focal; **Use preview focal for all methods** locks that native-equivalent value for SHARP and later stages.

## Scale

Focal is an intrinsic and is never multiplied by scene scale. `metric_scale` is a uniform world-space factor.

- Direct GS: DP2 depth is multiplied first; XYZ and footprint sizes therefore inherit the same metric scale.
- SHARP Native: `scale_gaussians()` multiplies `mean_vectors` and `singular_values` only.
- SHARP + DP2: the pinned Sharp_Depth_Injection stack documents an approximately 3.4x downstream world/NDC offset for injected depth. Sharp2 measures that offset on robust depth quantiles. It applies `1 / measured_scale` uniformly to Gaussian positions and sizes only when the offset is inside the expected compatibility envelope **and behaves as a uniform similarity scale**. Otherwise the enhanced reconstruction fails closed. The documented ~3.4 value is a guardrail, not a blindly applied constant. `metric_scale` is applied only after this normalization. The full diagnostic is stored in `geometry_checks/*.json`.

Invalid DP2 depth is never passed to the injection composer as NaN: no-hit/non-finite values are replaced with a finite far depth before inverse-depth pooling, matching the upstream depth loader behavior.

## UI contract

The command card exposes three fixed products: `01 SHARP Native`, `02 DP2 -> Direct GS`, `03 SHARP + DP2`. It shows the current camera source, native focal, scene scale and SHARP injection normalization. The previous GS is not hidden until a newly generated GS has loaded successfully.

Diagnostics has **Copy full log**. It copies the complete generation worker log, depth-preview worker log and host-completion log when available, plus panel-session diagnostics.

## Semantic worker

`setup.ps1` installs a Hugging Face Hub v1-compatible semantic stack (`transformers`, `diffusers`, `accelerate`, `safetensors`) by default. `-SkipSemantic` omits them. `semantic_worker.py` reports an actionable dependency error instead of only a raw import traceback.


## Pose-scale equation

For a validated RoMa correspondence, Sharp2 unprojects the anchor pixel with metric DP2 Z into `X_a`. VGGT provides the relative rotation `R` and translation direction/magnitude `t` in its common relative scene units. The candidate point is modeled as `X_b = R X_a + s t`, where `s` is meters per VGGT unit. With normalized candidate coordinate `u`, the horizontal equation is `s (t_x - u t_z) = u Y_z - Y_x` for `Y = R X_a`; the vertical equation is analogous. Sharp2 solves `s` robustly over both equations and validates it against reprojection and the candidate DP2 depth. A synthetic known-baseline test is part of the CPU suite.
