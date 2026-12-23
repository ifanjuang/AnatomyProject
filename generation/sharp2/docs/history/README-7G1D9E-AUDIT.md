# Sharp2 7G.1D.9E — audit and hardening

2026-12-10. Base `fb53bb1`. Diagnostic reference only; no default pipeline activation, no SHARP/UV0/PLY/background or UE5 modification. The current work is additive except for rejecting centers outside their admitted face and the explicitly versioned diagnostic UV1 output.

## Reproduced defects

1. A ray anchor inside a triangle did not guarantee the Gaussian center's orthogonal projection was inside that triangle. On triangle [(0,0,2),(0,1,2),(1,0,2)], anchor barycentric [.9,.05,.05] and mean [-.05,.05,2], the prior transport admitted a center outside the triangle. Now reason 7 rejects it. This is intentionally conservative: a neighboring valid triangle must be independently qualified rather than guessed.
2. The relative axial-depth tolerance (.015 by default) grows with camera distance. At depth 20 in native units, a sample at 20.2 was admitted by the old gate. The new optional `absolute_depth_tol` combines with the relative gate (both must pass), with rejection reason 6. No absolute metric units are assumed; the operator must first establish common scale. Existing relative-only behavior is retained by default and remains diagnostic.
3. UV1 previously evaluated the ray anchor even if the actual Gaussian center was tangentially displaced. With an anchor at [.2,.3] and center at [.25,.3], this offsets the UV by .05. Output schema `/2` defines `uv1` as the projected center UV, preserves the old value as `uv1_ray_anchor`, and records both barycentric bindings.
4. Large covariances can cross triangle boundaries despite a valid center. Compute exact extrema of the projection of a finite k-sigma ellipsoid in each barycentric coordinate. For the source triangle basis E, G is the 3x3 derivative of the three barycentric weights with respect to XYZ. For a center with barycentric b, the componentwise lower support bounds are b_i - k sqrt(G_i Sigma G_i^T). `footprint_margin` subtracts the requested barycentric margin as well. A negative margin indicates crossing or proximity, not necessarily a seam or anatomical error. `footprint_inside` is diagnostic by default; `--strict-footprint` rejects crossing with reason 8. This does not bound infinite Gaussian tails or establish UV/chart continuity across triangles. Do not blanket-enable strict mode in a production tessellated mesh.
5. The previous mixed-frame output could be accidentally consumed as a canonical-only asset. `--compact` emits only transported rows, preserving their original row indices in `source_row`; reason counts remain in the report. Default row-aligned diagnostic layout retains source rows, explicitly marked `mixed_source_diagnostic`. Neither layout is a production PLY. Rejected rows are not transported; original asset files are untouched.

## New diagnostics

- `uv1_covariance` is the projected 2x2 covariance J Sigma J^T, where J = UV_corners^T G. It characterizes the UV footprint locally, without pretending to establish cross-chart filtering or replacing the native photograph. Tested invariant under a known affine deformation using the consistent transformed gradient.
- `center_barycentric`, `uv1_ray_anchor`, `absolute_depth_error`, `footprint_inside`, `footprint_margin`, `source_row`, rejection histograms and layout tag. `facial_geometry_compare` now reports absolute errors in native units and separate reference/candidate overlap fractions, in addition to relative errors.
- Reuse the computed triangle deformation basis and barycentric derivative per used face. No new dependency or GPU assumption.

## Research review

- Tavatar, https://hailin545.github.io/tavatar/ (CVPR 2026): topology-derived face/vertex Gaussian attributes and stable local surface binding. Supports the need to check local geometry; does not justify using its trained avatar as a monocular identity estimator. Our covariance-footprint test is a separate analytic diagnostic, not a reproduction of Tavatar.
- Woop, Benthin and Wald, https://jcgt.org/published/0002/01/05/ : watertight ray/triangle intersection. This is a relevant reference for the future accelerated visibility backend. The existing bounded float64 ray oracle remains in use; no watertight algorithm or Embree integration is claimed. Explicitly test near-coincident surfaces and shared edges when the accelerated backend is introduced.
- Epic UE 5.9 Preview release notes https://dev.epicgames.com/documentation/unreal-engine/unreal-engine-5-9-preview-release-notes and Skeletal Mesh Rendering Paths https://dev.epicgames.com/documentation/en-us/unreal-engine/skeletal-mesh-rendering-paths-in-unreal-engine : Skin Cache and Deformer Graph are distinct paths. Do not assume one shared buffer API or automatic interoperability with a custom renderer. No native engine build tested. For future UE transport, keep packed source row mapping, topology digest, frame and schema validation separate from per-eye render sorting. Do not render mixed-frame diagnostics.
- Remaining model caveats from README-7G1D9E-final.md unchanged. RealDenseFace native replay is an experimental hook; Pixel3DMM native exporter, MICA, real FLAME/MHR/Sapiens2 cross-template correspondences and native inference qualification remain outstanding.

## Usage

```powershell
& $worker "$sharp\qualify_canonical_binding.py" 'Q:\Outputs\qualification\explicit-binding-input.npz' --output 'Q:\Outputs\qualification\binding-9e-audit.npz' --compact
```

Optional `--absolute-depth-tol <value>` only in qualified common native units. Optional `--strict-footprint --footprint-sigma 3.5` for a conservative comparison; not a recommended global production policy. Read `report_json`, require `schema=sharp2.canonical_binding/2`, and preserve `source_row` when mapping to the original PLY; no production export is provided. Old consumers must explicitly support `/2`, as `uv1` meaning changed.

## Qualification gate before 9F

1. Run actual RealDenseFace native search plus independent fixed-calibration experiment where representable, using the sealed context RGB. Verify native resources and completion hashes; validate projection and distinguish camera agreement from shape/scale accuracy.
2. Run Pixel3DMM native tracking and official projection test; qualify its camera/normal conventions and develop its native mesh exporter. Add MICA neutral comparator where feasible.
3. Compare Sapiens2, DP2 and facial estimates per region on common calibrated raster, without RGB, preserving source anatomy. Set absolute tolerances only after scale qualification; check depth and normal support, independent profiles/held-out views where available. Multi-photo optional.
4. Establish real FLAME/MHR/Sapiens2 correspondence, seam/chart and anatomical adjacency; test cross-face footprint transport rather than discarding all ordinary triangle crossings. No automatic geometry replacement until these gates pass.
5. Validate complete hybrid output and stereo renderer separately (no mixed frame, opacity/SH decisions, background byte/row preservation, correct packed-to-source identity, GPU/VR tests).

## Test results

35 targeted tests passed (20 existing + 15 new). Full CPU suite before the final one-line `/2` schema declaration: 936 passed, 32 skipped, 5 warnings, 37.95 seconds. The final targeted suite includes the `/2` assertion. Test counts are not evidence of real facial reconstruction accuracy. No CUDA, checkpoint, portrait or UE5 execution performed in this audit.
