# Dev14.23.7F — paired perspective raster audit

Base: 7E (`bc83577`). This release is diagnostic only; it neither changes the
7D transaction nor fills holes, densifies, or promotes any reconstruction.
It does not replace the camera calibration or independent-view qualification.
No dependencies, viewer code or model source revisions changed.

## Reuse a completed 7E qualification

After the existing Windows qualification ends, install this patch. Use the
specific qualification directory containing `native_transport/report.json`:

```powershell
. .\worker-env.ps1
$run = 'Q:\GS_Tools\Sharp2\validation_reports\<completed-run>'
& $Sharp2Python .\perspective_audit.py "$run\native_transport" `
    --output "$run\perspective_audit"
```

A successful 7E candidate is required. A 7D rollback produces
`skipped_no_candidate`, not a successful geometric validation. The 7F audit
itself does not read the grade PLY; the current producer (7E) still requires
its sealed Enhanced/grade job. Alternatively, use the new opt-in switch:

```powershell
.\qualify-multisource.ps1 -SmokeImage 'Q:\Inputs\SubjectB\portrait_b_full.jpg' -PerspectiveAudit
```

This implies NativeTransport and adds stages 09 (mandatory actual CUDA
orbit test) and 10 (paired perspective audit). Direct invocation also
executes the analytical orbit contract probe before real rendering.
The report preserves the distinction between completed diagnostic and rollback.

## Method and limitations

Read the hashed native reference and candidate PLY plus the recorded source
view contribution mass. Verify camera, row count, identical appearance bytes,
and file hashes before/after. Reconstruct the exact uniform scale baseline
from the native PLY and report's scale. No source/candidate modification.
Use five rigid world-to-camera orbit transforms, same for both states, centered
on the source camera's optical axis at the median Z of source-observed rows:
source, yaw +/-15 degrees, pitch +/-15 degrees. Raster grids limited to 250k
pixels per view; update intrinsics by half-pixel resize (independent X/Y).
Use actual rasterization (not merely projected center pairs), signed feature
moments of log camera-center Z and source-observed share, plus linear RGB.
The source-observed label uses recorded mass >= 0.05 pixel-alpha; it is not
physical visibility. A low-mass row may have been outside the source frame,
behind another surface, or simply faint; it is not a measured hidden surface.

Freeze the reference interior: alpha >= .9, log-center dispersion <= .05,
source-observed share >= .9, erode 1 pixel and exclude depth jumps > .05 log Z.
Flag high-to-low alpha (< .5) loss only within this support as an interior
coverage-loss suspect; report other loss separately. Connected components
use 4-connectivity. No evidence of actual connectivity or topology is claimed.
True changes of silhouette/disocclusion may still affect the metric, and
holes filled by another layer can evade alpha loss. Compare log-depth and
premultiplied linear RGB on mutually coherent interior; these are changes,
not photometric error against an independent target. Areas with little
source contribution are reported separately (persistent/new), not repaired.

Each view exports `scale_only.png`, `transport.png`, `classification.png`,
and `maps.npz`, with checksums and the exact virtual camera in report.json.
Classification: red = interior coverage-loss suspect; amber = other loss;
green = gain; blue = persistent low-source-mass; cyan = new low-source-mass.
Black is unmarked, not guaranteed correct. Colors overlap by precedence;
NPZ retains all separate masks. PNG RGB uses sRGB conversion for display.
The audit is intentionally not an automatic accept/reject gate.

## Tests

- Exact rigid camera, resize convention, source invariance and nonidentity
  raster probe, CPU reference raster and opt-in actual gsplat CUDA.
- Natural depth boundary vs interior alpha loss and unknown source support.
- Sealed fixture, hash mismatch, immutable source/candidate, rollback skip.
- Synthetic planar tear: 576 rows, radial scale 1.3 on one half (intentionally
  exaggerated test, not a permitted 7D correction). Frontal image remains
  unchanged to numerical precision and no interior alpha loss is found;
  at +/-15 degrees, 22 suspect pixels in each virtual view on CPU reference.
- Real Windows/CUDA qualification and independent geometry remain pending.
