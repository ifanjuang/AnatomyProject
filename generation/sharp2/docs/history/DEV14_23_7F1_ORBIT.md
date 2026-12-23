# Dev14.23.7F.1 — bounded wide-angle perspective audit

The 7F comparison remains read-only and relative to the uniformly scaled native
reference. This is not a new-view ground-truth test or a publication gate.

Presets: `fast` (5 views, ±15°), `enhanced` (9 views, ±30°), `vr` (default:
17 base views, ±45° on both axes, four ±30°/±30° diagonals whose actual orbit
angle is 41.41°). `custom` requires `--max-angle` in [1,45]. Diagonals are added
for custom limits >=30°. Camera center follows a sphere around the fixed
axis-centered reference pivot. Same intrinsics for both reconstructions, no
zoom to hide gaps. Report contains actual orbit angle, camera center, both
framing proxies and per-view elapsed time. The median pivot is not a segmented
subject centroid. In-frame center and border alpha statistics are not exact
footprint clipping measures.

VR may add up to eight midpoint views, one round along axial directions only.
Adjacent views must both have reference interior support; an interior loss
component >=4 pixels or fraction >=0.001 prioritizes refinement, with alert
transitions first. These resolution-dependent values schedule extra renders;
they do not approve or reject geometry. A gap between sampled views may still
hide a defect. The raster pixel budget defaults to 250,000 (maximum 1,100,000),
all views execute sequentially. Fine details may require a higher resolution.

```powershell
. .\worker-env.ps1
& $Sharp2Python .\perspective_audit.py "$run\native_transport" `
    --output "$run\perspective_vr" --preset vr --extra-views 8
```

If transport rolled back, audit still returns `skipped_no_candidate` and does
not produce comparative renders. Investigate the transport report first.
To run full qualification with VR sampling:

```powershell
.\qualify-multisource.ps1 -SmokeImage 'Q:\Inputs\SubjectB\portrait_b_full.jpg' `
    -PerspectiveAudit -PerspectivePreset vr
```

No dependency changes. No change of geometric admission or rollback policy.
CPU reference tests and native CUDA orbit probes cover ±45° and a diagonal;
the latter must run on the Windows GPU. No automatic repair. MSVC environment
initialization remains separate; keep the already working compiler session.
