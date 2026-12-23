# Dev14.23.7E — differential and continuity audit (diagnostic)

Base: 7D.1 `88d79e1`. No change to native transport eligibility, thresholds,
solved field, topology, or acceptance policy. Audits run after a candidate
passes the existing transaction; failure of the audit prevents publication.
The ordinary 7D rollback remains available and does not produce an audit file.

## Row and edge contract

`deformation_audit.npz` is bound by SHA256 in the native spatial report.
Row order is the sealed native LHW order. Edge column 0 is right (i+1), column
1 is down (i+W); no row or layer wrapping. No cross-layer links. Code 0 is no
edge, 1 unobserved, 2 depth boundary, 3 ambiguous steep, 4 unsupported native
3D extent, 5 plausible continuity. Codes 2–4 are not proof of occlusion or of
physical connectivity: they are excluded from continuity gap scoring. A true
crease/steep surface may remain unknown. No gap filling. No inferred hidden
surface normals. Projected comparability and new gap masks use the fixed
source and two yawed orbit cameras (0, -15, +15 degrees); these are pairwise
2-sigma projected support proxies, not visibility-aware rasterized views.

The local differential is evaluated using the exact screened raster inputs
and chosen strength used by the 7D hybrid transport. All metrics are relative
to the uniform similarity baseline, not to the pre-scale native model. J =
f(I + x grad(log f)^T); principal stretches, determinant, condition number,
deviatoric log strain, camera-axis shear (normalized Gram off-diagonals),
actual ellipsoid volume ratio, center residual and covariance disagreement
are recorded only for changed rows. Smoothness is explicit; a derivative at a
raster knot is not a unique material deformation gradient. Relative covariance
stretch is svd((J L0)^-1 L1), invariant to orientation/eigenvalue ordering of
Gaussian roots. Normal-thickness comparison uses J^-T times the native short
axis only when the native short axis is at most half the middle axis; it is a
proxy rather than a measured normal. NaN means unavailable, including for
unmodified rows. The continuous J cannot characterize discontinuities caused
by discrete admission; the graph supplies a separate diagnostic for those.

Audits are informational, not new reject thresholds; tune with real CUDA runs
and independent views before using them to automatically repair or reject
geometry. CPU arrays are compact per-row/per-edge outputs, with batched FP64
linear algebra on the geometry device. Real peak memory and runtime not yet
measured. Native transport still requires the sealed Enhanced/grade job and
is limited to 1.1 MP. No changes to the viewers.

## Reproduction on a previous sealed job

```powershell
. .\worker-env.ps1
& $Sharp2Python -m pytest -q -rs test_deformation_audit.py test_jacobian_audit.py test_native_transport.py
$job = 'Q:\GS_Tools\Sharp2\validation_reports\multisource-20261208-175824-de006e66\jobs\20261208-175843-43064334'
$out = Join-Path (Split-Path (Split-Path $job)) ('native-7E-' + (Get-Date -Format yyyyMMdd-HHmmss))
& $Sharp2Python .\native_spatial.py $job --output $out --transport
```

If accepted, inspect report.json, row_visibility.npz and deformation_audit.npz;
if rejected, inspect the existing rollback reasons. Full reconstruction can
also be tested with qualify-multisource.ps1 -SmokeImage ... -NativeTransport.
