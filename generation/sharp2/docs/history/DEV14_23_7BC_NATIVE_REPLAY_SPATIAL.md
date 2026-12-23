# Dev14.23.7B/C.0 — Native replay and sealed spatial comparison

Base: `1f68401` (Dev14.23.7A.2). The user's real Windows report from job
`20261208-175843-43064334` passed all eight prior stages. Real observations:
1,179,648 Gaussians (2×768×768), native scale 1.9092412, f/W 2.2379807,
maximum target-Z error 2.38e-7, 462,263 unique projected prior pixels (46.28%),
pooled uniform scale 1.195695925, and 31.64% of sampled curve intervals with log
slope below 0.05. These last intervals are not a fraction of actual splats.
The report explicitly says reconstruction quality unqualified. The new
implementation has not yet been executed on that workstation.

## B: reuse the native network output, not a second network pass

Pinned source audit: ML-SHARP `aed6527499ef91cba3b54c18d49a870f25947190`,
`src/sharp/models/predictor.py` lines 103–197 calls the final composer once with
`delta`, `base_values`, `global_scale`; composer computes the sizes after mean
activation, then multiplies positions and sizes by `global_scale`. The pinned
`sharp.cli.predict.predict_image` only calls the supplied predictor with the
resized image and `f/W`, then performs the native camera/covariance transform.
No external file or dependency is patched here. One native network call is
followed by a replay of the exact native composer inputs; the original
`predict_image` adapter still performs both preprocessing and unprojection. No
second monodepth, feature model, or prediction head evaluation. No copy of
upstream projection mathematics. Hooks are restored on failure; retained
input references are released on callback failure, fit failure or replay
failure. The replay rejects a different tensor shape, device, dtype or
normalized focal, missing/multiple calls or an unexpected composer interface.

The grade function, radial transform and numerical acceptance thresholds are
unchanged. This is still two composer calls and two covariance decompositions,
not a claim of twice the speed. Report includes observed call counts, host
wall times and unique retained tensor storage bytes (not VRAM peak). The
actual GPU peak is still recorded by the existing worker. Native-reference
requests bypass the old Enhanced-only runtime cache, which cannot reproduce
that extra artifact. The new native/grade comparison uses exactly one set of
predicted base and delta values. The native reference retains its separate
SHA-256 and LHW provenance; large intermediate tensors are not persisted.

## C.0: spatial comparison before any new local warp

`spatial_grade_audit.py` runs on a sealed, unscaled, single-frame Enhanced job
with an immutable native reference. It validates the existing producer
contract and native manifest, checks hashes, row count, camera-ray drift,
layer ratios and protected appearance. It reuses the same fixed centre-pixel
pairs as the A.2 report. This is still not visibility-aware: invalid prior
pixels and unsupported samples are NaN, never filled. No grade/source/PLY
is overwritten, and output must be outside the input job.

The report compares the native result, a robust pooled uniform log-median
similarity, and the histogram grade. It also reports equal-tile median scale
on an 8×8 partition, with at least 128 matched pixels and 15% valid-prior
coverage per eligible tile; these are reporting defaults, not acceptance
thresholds. Regional spread exposes image-space scale heterogeneity; the
scale fit is evaluated on the same observations and not independent truth.

Actual native-grid adjacent-pair log-depth differences are compared with
those of the grade on fixed representative layer-0 samples. Only pairs with
finite continuous DP2 and native Z (absolute log jump <0.08) and appreciable
native relief (>=0.002) are used. Near-flat ratio fraction (<0.05 absolute)
and reversed direction fraction are over those *edges*, not all primitives,
not physical volume compression, and not a 3D Jacobian certificate. These
thresholds are exploratory and intentionally not grade acceptance rules.

`maps.npz` and transparent PNG previews include native, scale-only and grade
signed log error, grade-minus-scale absolute error (negative is better), grade
log radial scale, optional equal-tile scale residual, and actual native-grid
relief ratio along X/Y edges. PNGs have fixed clipping ranges documented in
the JSON: residuals/log ratios ±0.3 (white zero); relief ratio 0–2 (white one).
Unsupported pixels are transparent, negative relief clips to the low color,
and the NPZ retains exact values. Native-grid edge maps are not image-space
maps and need no resampling to compare their own x/y statistics.

With `--export-scale-only` the diagnostic publishes a third PLY outside the
job, using only the pooled similarity scale. All XYZ are multiplied by s,
all log-scales receive log(s), quaternion/opacity/color bytes stay unchanged;
native camera metadata and row order are retained, disparity quantiles updated.
No decode/re-encode of appearance. Experimental guard s in [0.1,10]; outside
that interval report rejection and do not export. The PLY is labeled a
comparison-only candidate, not an accepted metric reconstruction. It is not
an input to the later multisource solver unless explicitly selected/validated
in a future development. The existing schema/Windows-detached PLY validation
is reused. No viewer or engine registry changes.

## Workstation

Apply incremental archive over A.2. No setup, engine upgrade or new CUDA cache.
To audit the existing A.2 job without any new inference:

```powershell
cd Q:\GS_Tools\Sharp2
. .\worker-env.ps1
$job = 'Q:\GS_Tools\Sharp2\validation_reports\multisource-20261208-175824-de006e66\jobs\20261208-175843-43064334'
$out = Join-Path (Split-Path (Split-Path $job)) ('spatial-audit-' + (Get-Date -Format yyyyMMdd-HHmmss))
& $Sharp2Python .\spatial_grade_audit.py $job --output $out --export-scale-only
```

For the new full qualification:

```powershell
.\qualify-multisource.ps1 -SmokeImage 'Q:\Inputs\SubjectB\portrait_b_full.jpg'
```

Stage 06 verifies the sealed native and Enhanced outputs and the new
single-forward/replay counters. Stage 07 writes `spatial_audit/report.json`,
`maps.npz`, PNGs and `scale_only/000000.ply` under the qualification directory,
not inside the original job. The 07 report is diagnostic only. If the sealed
input is incompatible or support insufficient, the stage fails explicitly;
prior stages and original references remain intact. Send the main report,
05 log, geometry_checks/000000.json and spatial_audit/report.json.

## Tests and remaining limits

Synthetic CPU fixtures verify varied native scales, repeat frames, mismatch
rejection, hook cleanup, exact fixed pixel support, full relief retention for
uniform scale, localized flattening with NaN gaps, source integrity and
protected encoded attributes in the scale-only PLY. Native optional test
uses the actual installed pinned composer and `predict_image` without model
weights and compares native replay to two independent composer invocations;
it skips on this development host, where upstream packages are absent.
Windows CUDA checkpoint inference, memory and timings must be requalified.

Do not change the default grade to a new local field yet. Next: use the sealed
native/scale-only candidate, visibility-aware fixed support from gsplat,
`GeometryEvidence` and existing screened solver/transport; audit full Jacobian
and layer handling before any local warp is promoted. Native/corrected
single-camera agreement alone does not establish physical shape or hidden
geometry. No source model upgrades or changes to the earlier qualification
thresholds.
