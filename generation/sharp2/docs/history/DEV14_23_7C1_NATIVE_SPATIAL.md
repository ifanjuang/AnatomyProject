# Dev14.23.7C.1 — native raster evidence (opt-in)

Base: Dev14.23.7B/C.0 (`3f58762`). A.2 was qualified on one real Windows/RTX 4090 job; B/C.0 replay has not yet been natively qualified. No new dependency or change to engine.py, source pins, presets or Enhanced default. The native/grade PLYs and sealed prior are read-only.

## Why
The fixed layer-0 centre proxy sampled 46.3% of the DP2 raster. The histogram grade had near-flat sampled intervals and degraded some tail errors. Before moving a Gaussian, assess actual compositing across both layers. This is a pilot, not a reconstruction-quality acceptance gate.

`native_spatial.py` uses the existing direct-feature raster path, not native top-contributor IDs, to render `[log(z)-median(log(z)), (log(z)-median(log(z)))², layer0_indicator]` with ordinary alpha compositing. Dividing by alpha gives conditional moments and layer-0 contribution share. The inferred depth is a geometric mean of *centre* Z, not expected linear depth, nearest visible surface, or a measurement. It ignores per-splat axial covariance and may miss unresolved or incorrectly reconstructed surfaces. A signed-feature analytical probe is required before actual CUDA use. ReferenceRaster tests and a fake fixture backend are explicitly distinct from native qualification.

Fixed native support requires alpha >= .9, log-depth spread <= .05, and bounded cancellation tolerance. The pilot also requires >=15% of valid prior pixels and >=4 eligible spatial regions before scale admission. These are conservative uncalibrated engineering guardrails, not learned confidences or generally optimal values. Existing `cross_source.depth_agreement` supplies an equal-region robust scale; compare native and grade on the common fixed native support, report lost support separately, and do not silently admit scale when global agreement fails.

`--solve` is optional: on an admitted scale, reuse `GeometryEvidence.propose`, `robust_fusion.solve` (preserve-detail preset), `transport_support` and `deformation_field.build` on the supported raster, exporting a proposal only. No correction of PLYs, no transport, no hidden-layer extrapolation or new model inference. A rejected gate is a diagnostic result, not a reason to relax thresholds. DP2 is the only external prior in this stage. SAPIENS2/MoGe-3 can be integrated after camera/visibility validation, not blindly added as votes.

## Windows qualification
Use the existing Legacy Python 3.13 environment. No setup. From project root:

```powershell
. .\worker-env.ps1
& $Sharp2Python -m pytest -q test_native_spatial.py
$job = 'Q:\GS_Tools\Sharp2\validation_reports\multisource-20261208-175824-de006e66\jobs\20261208-175843-43064334'
$out = Join-Path (Split-Path (Split-Path $job)) ('native-spatial-' + (Get-Date -Format yyyyMMdd-HHmmss))
& $Sharp2Python .\native_spatial.py $job --output $out --solve
```

This works with the A.2 job without re-running SHARP. Inspect `report.json`, `maps.npz` and PNG previews. `status=diagnostic_complete` does not mean scale or geometry was accepted. `moment_probe` must pass on native CUDA; report `scale_gate_reason`, fixed/common coverage, layer shares, and solver state. Do not copy any report maps into a sealed producer job. If using the B/C.0 producer, run the usual qualification independently to verify single-forward replay.

## Next
Only after native results: validate projected primitive footprint and per-primitive contribution (existing `surface_evidence` / `contribution_weights`), then transport from native + similarity rather than grade baseline. Use fixed masks, Jacobian/sigma-point checks, protected appearance and rollback, and independent view validation. Do not equate low log-centre spread with small physical thickness or guaranteed visibility.
