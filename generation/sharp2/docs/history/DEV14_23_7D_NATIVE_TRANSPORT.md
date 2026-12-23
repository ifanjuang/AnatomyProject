# Dev14.23.7C.2 / 7D — native visibility and candidate transport

Base: 7C.1 (`c61a979`). Existing SHARP/DP2 dependencies and engine registry are unchanged. No UE/Unity changes. Single unscaled sealed still at <= 1.1 MP only. Opt-in, never updates the original job, never promotes a result to Enhanced. A successfully executed qualification can legitimately reject a candidate.

## Run (Windows, existing job)

```powershell
. .\worker-env.ps1
& $Sharp2Python -m pytest -q -rs test_native_spatial.py test_native_transport.py
$job = 'Q:\GS_Tools\Sharp2\validation_reports\multisource-20261208-175824-de006e66\jobs\20261208-175843-43064334'
$out = Join-Path (Split-Path (Split-Path $job)) ('native-7D-' + (Get-Date -Format yyyyMMdd-HHmmss))
& $Sharp2Python .\native_spatial.py $job --output $out --transport
```

`--visibility --solve` runs the evidence without transport. `--transport` implies both. For a fresh real inference, `qualify-multisource.ps1 -SmokeImage <image> -NativeTransport` adds stage 08; the report records the candidate decision independently of the process exit code. Keep the 7A.2 producer intact; 7B replay remains independently subject to real inference qualification. No setup rerun.

## Method and limitations

- Source-view linear RGB feature gradients yield per-row total and admitted alpha contribution sums; a signed feature moment probe and analytic per-row probe check the backend, plus mass conservation on every backward pass. Units are pixel-alpha mass, not probability. No new CUDA kernel or gsplat migration.
- Axial standard deviation is `sqrt(Sigma_zz)/Z` in camera axes. The raster mixes squared relative sigmas by contribution and combines the RMS with between-centre log-depth dispersion. This is a linearized screening proxy, not the exact distribution of surface intersections.
- Initial gates: alpha >= .9, centre log spread <= .05, axial RMS <= .05, combined spread <= .075; row mass >= .05 pixel-alpha, >= .98 of mass in the admitted support, relative sigma <= .05. Empirical, deliberately conservative. Low mass / unsupported rows remain unchanged by the *local* warp. Global similarity affects all rows equally. No claim that layer 0 is necessarily visible or that all occluded geometry is identified. Infinite tails and independent viewpoints are not certified.
- Reuse the spatial scale gate, GeometryEvidence and screened multigrid solver. Baseline is a camera-centred uniform similarity of native SHARP. Confirm baseline support and depth-raster invariance before local warp. Full admission + finite 2-sigma footprint checks, existing guarded ray and hybrid torch Jacobian/cubature transport. No histogram-grade geometry used for candidate construction; grade remains a comparison. Existing local warp caps/strengths unchanged.
- Transaction uses RGB+ED (expected centre Z) and existing photometric/depth guards. Additional same-semantics conditional log-depth gate on fixed support requires solver-target median gain, no DP2 median/p95/p99 regression on active support, no lost fixed support, and protected p95 <= .002 log depth. A rejection is not an installation failure; no candidate PLY is published. Only the first accepted existing transaction proposal gets the additional log-moment gate; if that fails, conservatively roll back rather than search further strengths.
- `native_row_evidence.npz`, `row_visibility.npz` (if scale+solver admitted), `maps.npz`, `report.json`; optional `native_transport/000000.ply` only on acceptance with native backend. Injected test backend cannot publish via the CLI path. Output digests and sealed input checks; no overwrite. Retain reports on rejection. No densification, semantic refinement, independent geometry certificate, or 7E full deformation Jacobian audit. Native CUDA backward and memory/performance remain to be tested on RTX 4090.
