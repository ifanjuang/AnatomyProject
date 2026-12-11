# Dev14.23.7F.2 — conservative subject mask isolation and initial relief audit

Based on 7F.1 `be4c99a`. No dependency/profile changes. The actual Windows
qualification `multisource-20261209-093228-7044e4e9` passed all twelve process
stages, but native transport rolled back, so perspective comparison skipped.
The aggregate report does not disclose the rollback reason. Read the original
`native_transport/report.json` before tuning any gate. Do not treat successful
synthetic probes as independent geometry validation.

## Subject isolation (opt-in CLI, native still only)

Use a grayscale PNG precisely aligned to the sealed `cache/000000.png` (same
orientation, crop and dimensions). White >=250 is subject evidence, black <=5
is background evidence, intermediate values are unknown. No implicit resize,
model selection or mask inference. SAM/SAPIENS integration remains pending.

```powershell
. .\worker-env.ps1
& $Sharp2Python .\subject_isolation.py $job $mask --output $out
# After examining report/row labels, use a NEW output folder for optional PLY:
& $Sharp2Python .\subject_isolation.py $job $mask --output $out2 --export
```

This path only requires the verified native reference and sealed source cache,
not the grade, accepted transport or fresh inference. At most 1.1 MP. Uses
existing direct-feature gradient visibility, eroded subject/background masks,
and row labels 0 unknown / 1 subject evidence / 2 background evidence. Candidate
removes only class 2 (>=0.05 pixel-alpha, >=99.5% of contribution in eroded
background). A source-view gate protects all non-eroded-background pixels:
max per-channel linear RGB and alpha differences <=0.005. Thresholds are
experimental. Unknown or occluded rows are kept; this is not full 3D subject
segmentation and may leave residual background in side views. No automatic
repair, opacity edits, or inferred hidden surfaces. Original PLY and producer
cache remain immutable; export preserves surviving native row bytes and records
stable source row IDs in `row_labels.npz`. The candidate is a new asset, not a
replacement for an existing row-aligned physics/appearance payload. Do not
reuse such sidecars without applying the row mapping.

## Initial relief audit (diagnostic, not acceptance gate)

After accepted local transport, compare 3D chord turning angles over native
right/down chains at strides 1, 2, 4. Every edge in a chain must have native
continuity class 5; depth boundaries, unknowns and unsupported edges are
excluded, not smoothed. Compared against the similarity baseline. Features
with >=5 degree native turning angle are flagged for >25% loss. These are
experimental proxies; not principal curvature, a signed crest/valley measure,
a measured crease angle or physical scale-space analysis. Per-row native and
candidate angle maps and flags are in `deformation_audit.npz` schema /2, in
addition to all prior audit arrays. NaN means unavailable, not planar. No
changes to solver weights, falloff, acceptance thresholds or transport geometry.
Future work: anisotropic correction regularization, signed curvature/normal
constraints and source-independent observations. Do not soften real edges or
occlusions based on an uncertain estimate.

## Qualification

CPU development tests: 720 passed, 30 skipped (see test log). Native Windows
CUDA, real-mask behavior and large-model memory use not tested here. Existing
qualification includes the new synthetic tests; the standalone CLI is opt-in.
