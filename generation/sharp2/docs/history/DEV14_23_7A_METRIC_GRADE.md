# Dev14.23.7A — Corrected SHARP metric grade and native reference

## Evidence and scope

Workstation report `multisource-20261208-164136-c20a12f0`: DP2 Small at 816x1224 succeeded; SHARP performed both passes, then the legacy distribution-scale guard rejected 0.8512x (relative MAD 0.0005). That measured ratio is **not** a measurement of the actual initializer scale. Earlier Python 3.13 import and gsplat CUDA qualification succeeded on the user's workstation; no new native run is claimed here.

Pinned source review:
- `apple-aiml-research/ml-sharp@aed6527499ef91cba3b54c18d49a870f25947190`: `models/initializer.py` `_rescale_depth`, `models/predictor.py` `forward`, `models/composer.py` `_mean_activation` and `forward`, `utils/gaussians.py` unprojection/covariance and PLY export.
- `gitcapoom/Sharp_Depth_Injection@4b702aae4e312d5674ad33583cb1b66a857cce4e`: `predict_with_depth.py`, `external_depth.py`, `depth_grade.py`, `tests/test_self_consistency.py`.
- The external wrapper's `f_px / width` is not the native initializer's `global_scale`. Its self-consistency test converts a captured inverse depth with the same assumed factor in both directions; it does not demonstrate metric correctness against the world-camera output. The native activation also uses an inverse-depth epsilon of 1e-3.

## Corrected contract

Let S be the per-frame native scale passed to the composer and m=(x,y,z) its activated normalized mean. In the native camera, Z = S*z. Grade the actual first-layer Z (not `f/W / disparity`) to target T. Before size activation use `m' = m * T / (S*z0)` with the same multiplier for all layers at that native grid cell. This uses the already-activated coordinates, so the upstream epsilon is neither duplicated nor dropped. Camera unprojection is linear and preserves Z for the reviewed identity extrinsic. User metric scale is still a separate XYZ/size scale.

`sharp_metric_grade.py` temporarily instruments the native composer, with exception-safe restoration. It runs two independent native passes, verifies scale/shape/camera-Z/target-Z/repeated-native-Z and radial correspondence. Current numerical gates: maximum relative Z/layer error 2e-4, maximum ray drift 0.5 px, no meaningful layer-order crossing, positive finite sizes and near-unit quaternions. These are deliberately conservative numerical gates, **not calibrated reconstruction-quality thresholds**. Any failure rejects the candidate; `geometry_checks/<frame>.json` records the failure stage before export. The old offset diagnostic is retained solely for historical reports/tests. No downstream 1/3.4 or reciprocal histogram-ratio correction is performed.

DP2 invalid values are excluded from curve fitting, not replaced with the maximum. Degenerate distributions use a uniform median scale, preserving relief. The upstream percentile grade remains a global distribution fit; log-depth curve slope and radial scale summaries flag possible compression or stretching. Projected center residuals use nearest DP2 pixel as a proxy, not a visibility-aware surface metric. Native SHARP size activation is retained, not a full covariance Jacobian. Hidden layers retain their local native Z ratios, which does not establish their true geometry. No new intrinsics or focal estimation, visibility-aware correspondence, local deformation or multisource admission is activated by this patch.

## Workstation A/B

Apply only the incremental patch over Dev14.23.6C, retaining `engine-registry.json`, the `.sharp2-worker-py313` worker, model weights, source pins, and the active CUDA cache. Do not rerun setup or migrate. Run from the previously configured PowerShell session:

```powershell
.\qualify-multisource.ps1 -SmokeImage "Q:\Inputs\SubjectB\portrait_b_full.jpg"
```

The legacy qualification stage names `05-r0` / `06-r0-contract` are kept for compatibility; the actual `PLY/<frame>.ply` is the corrected Enhanced comparison baseline. `--save-native-reference` is passed to the engine by qualification; the uncalibrated native SHARP PLY is published separately in `native_reference/<frame>.ply`, with its own SHA-256, native LHW grid and input image/depth-cache digests. Normal Enhanced runs do not duplicate the PLY. Native reference publication validates the reviewed PLY schema, point count and audit before publishing. The native reference is retained even if the corrected candidate subsequently fails. No viewer path or asset format is changed.

Inspect `geometry_checks/000000.json`, `native_reference/000000.json`, the main report, and both PLYs from the same camera and independent lateral views if available. Compare `native_global_scale`, `focal_over_width`, `target_z_max_relative_error`, `ray_drift_px`, `layer_ratio_max_relative_error`, `grade.log_slope`, and `corrected_prior_error` against `native_prior_error`. A successful numerical grade is not independent metric verification. The next comparison is native SHARP + actual DP2 spatial evidence using the existing GeometryEvidence and guarded hybrid transport; do not activate that path as default before real A/B results.

## Installation notes

The prior two setup/qualification hotfixes are included in versioned history (PowerShell `${name}`, SplatReg packaging build environment, preflight imports). No source/registry/package upgrades. Git-origin normalization, generated build-directory handling and Windows compiler automation remain separate follow-up work. Native source integration test runs automatically when the pinned upstream modules are installed; on the development host they are absent. Tests on this host use CPU and synthetic fixtures, not the user's photo or weights.

## Dev14.23.7A.1 review — numerical correctness is not geometric quality

Rechecked the actual merge b19c837 and its incremental archive against the pinned upstream initializer/composer and grade implementation. The former measured 0.8512 histogram offset is not a direct measurement of the initializer scale: the old adapter used focal/width where the composer later multiplies by its per-frame scale, and inverse depth includes an epsilon. The new adapter measures that scale explicitly, and derives the target from already-activated means. No changes to the grading algorithm or generated Gaussian geometry in this review.

Two synthetic adversarial cases show why `status=passed` only validates the numerical contract: (1) a reversed spatial depth prior with exactly the same scaled histogram passes with zero target-Z relative error, despite large local residuals; (2) a monotonic grade with a plateau passes despite a zero log slope over 66.0% of sampled log-depth intervals. These are controlled CPU fixtures, not measurements on a real model/image. The legacy `bounded` preset remains histogram grading with zero minimum slope; its name must not be interpreted as a full deformation bound.

A fixed-support `paired_prior_audit` now compares native centres, a robust paired log-median uniform scale, and the graded centres on the same unique projected DP2 pixels. Pixel selection uses the native centre nearest to the pixel centre, with stable row order on ties. The report includes matched count, prior coverage, signed and absolute log errors, and a comparison of median and p95 error against uniform scale. This is not a visibility-aware metric. `geometry_risk_flags` reports near-flat intervals, worsening on the proxy, or insufficient support; `reconstruction_quality_status=unqualified` is explicit even when none of these flags occurs. These are diagnostic flags, not automatic grade acceptance or rejection. No inferred geometry is certified by agreement with a monocular prior.

Remaining work before a production Enhanced default: independent camera/intrinsics verification, visibility-aware fixed-support raster metrics, full covariance transport of the spatial field and conditional layer treatment. A radial map preserving the input projection is not a guarantee of correct off-axis geometry. Prefer one native inference with captured composer state for the next A/B implementation, subject to memory and reproducibility tests; do not activate unvalidated local correction, densification, or dependency upgrades yet.

### 14.23.7A.2 — Windows publication fix

The Windows 3.13 qualification reached the targeted tests with all R0 imports
available, then failed at native reference publication. It did not reach new
CUDA parity/raster or real inference checks. Two independent issues were found:

- Relative paths in the native reference report must use portable POSIX syntax,
  irrespective of the host filesystem (`Path.as_posix()`).
- A rejected native grid left an owned `numpy.memmap` referenced by the
  exception traceback. Windows denied unlinking the temporary PLY, masking the
  original grid-count error. Transactional validation now opts into detached
  reads (`mmap=False`), including the Enhanced PLY writer and final R1 candidate
  check. The exact metadata offset follows the validated header and vertex byte
  length, not an array-specific `offset` attribute. Regular read-only analysis
  retains the mapped default. The detached path trades one vertex array of
  host RAM per validation for deterministic release of file handles; it does
  not allocate GPU memory. Other callers are not globally converted.

Regression tests retain the rejection traceback and assert that temporary files
are removed, prohibit memory mapping during native publication, verify the
successful retry and both portable paths, and reject mismatched camera metadata.
No admission threshold, model, geometry algorithm, external engine or local
worker configuration has changed.

Linux CPU verification: 30 focused tests passed; full suite 668 passed,
25 skipped (including unavailable CUDA, upstream SHARP/plyfile and GUI).
Windows-native qualification remains pending; these tests exercise the failure
mechanism without claiming a native Windows filesystem run.
