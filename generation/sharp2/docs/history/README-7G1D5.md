# Sharp2 Dev14.23.7G.1D.5 — Native Photographic UV

Additive against 5db305e (7G.1D.4). Independent CPU reference and diagnostic export; no changes to SHARP, its background, the existing PLY format, or UE5. Implements a photo-space precursor to GTAvatar-style UV textured surfels, **not GTAvatar training or canonical FLAME/MHR binding**. The official research uses monocular video, template mesh UV and learned material textures: https://kelianb.github.io/GTAvatar/ ; https://github.com/KelianB/diff-surfel-rasterization-uv-tex . Implementation here is independent; no external source copied or compiled.

## Contract

- Use sealed native upright/rectified RGB cache PNG byte-for-byte; never treat interpolated RGB or predicted albedo as the original. Existing pointmap must pass its camera audit and use the exact same HD subject matting evidence.
- Build visible Sapiens2 surface only. Require alpha >= .99 in the selected subject, valid depth, and conservative projected 3.5-sigma footprint protection. No background Gaussians added. This independent reference has no full scene/background. In the future hybrid scene the native SHARP background must remain unchanged; this export does not implement that merge.
- `photo_uv.npz`: rows correspond exactly to `surface.ply` order; `uv_center` and `uv_jacobian` in normalized top-left pixel-center UV; local `(s,t)` measured in standard deviations of the two tangent axes. `frame` columns U,V,N form a right-handed camera-space frame, consistent with the estimated normal; sign flips preserve covariance. `tangent_sigma_world` maps local coordinates to source camera space. `photo_K` is **effective geometry K mapped exactly to native photo pixels** via inverse pixel-center resize; separately report the original physical native K. This avoids silent scalar focal rounding errors.
- Exact reference: project actual ray/plane intersection into the source camera, not merely the Gaussian center. Affine approximation: `uv = uv_center + uv_jacobian @ st`. Evaluate deviation on 16 directions at 3.5 sigma; sampled error is not a rigorous bound. Use exact projection by default until a tolerance is qualified.
- `support.npz`: original geometry-grid depth, trusted core, native texture support computed with strict inverse-depth interpolation and depth-step rejection. Texture reads reject any active bilinear tap outside trusted support and reject inconsistent depth. Local depth compatibility (3.5% relative) is a diagnostic heuristic, not true visibility or metric anatomy. Native core comes from HD matting, not an independently inferred full-resolution mask. Do not copy background into a new Gaussian. `photo.png` contains the complete original RGB, including the background, but background texels are not eligible for subject texture sampling.
- Optional aligned Sapiens normals stored as floating camera-space XYZ at their actual aligned grid resolution, not fabricated 4K detail. Conversion to oriented tangent frame is performed at sampling; reject directions deviating more than 45 degrees from surface normal (allow known sign ambiguity). Invalid normal -> flat local (0,0,1). This is not a baked shared tangent atlas; canonical UV normal baking requires a consistent mesh tangent basis and seam handling, subsequent work.
- `surface.ply` is a standard SH0 color fallback with geometry-grid RGB. A conventional viewer ignores the sidecars. No textured PLY compatibility claim. `report.json` seals PLY, photo and sidecars with SHA-256. `prepared.npz` remains diagnostic source evidence.
- Reference CPU renderer: exact ray/plane intersections, finite 3.5-sigma support, depth sort per pixel, linear RGB alpha compositing. Flat, exact, affine and diagnostic normal modes all use identical opacity/geometry. Invalid texture samples fall back to constant surface color, not an invented texture. No SHARP volumetric composition; not a gsplat numerical parity test. No production GPU renderer, no occluded texture completion, no mipmap filtering. Source and oblique CPU test scenes are synthetic. Very small reference budget (8 million pixel/primitive pairs).

## Qualification on Windows

Use the existing `$worker`, `$ctx`, `$root`, exact pointmap and mask from README-7G1D.md. No changes to Python packages or CUDA. This branch is independent of SAM 3D Body.

```powershell
cd Q:\GS_Tools\Sharp2
$worker = "$PWD\.sharp2-worker-py313\Scripts\python.exe"
& $worker -m pytest -q test_photo_uv.py test_direct_anatomy.py test_native_photo_reference.py test_subject_density_guard.py
& $worker .\demo_photo_uv.py "$PWD\validation_reports\photo-uv-demo-$(Get-Date -Format yyyyMMdd-HHmmss)"
& $worker .\qualify_photo_uv.py $ctx "$root\pointmap.npz" `
    --subject-mask "$root\mask\evidence.npz" `
    --output "$root\photo-uv-$(Get-Date -Format yyyyMMdd-HHmmss)" `
    --stride 4 --device cuda
```

Once aligned normal evidence passes its separate camera/axis qualification, add `--normals "$root\normals\evidence.npz"`. Start with existing 1 or 4 MP HD context. Native RGB is retained at full resolution regardless of geometry stride. `--device cuda` only selects the existing Sapiens preparation device, **not** a GPU textured renderer. Review the report and preview PLY; the PLY alone intentionally does not display continuous textures. Return `report.json` and `camera.json` first. Do not send the full RGB/NPZ bundle unless needed.

## Next

1. Real-image geometry and mask qualification on SubjectA/SubjectB; extend to provenance-checked Sapiens/DP2 hybrid depth.
2. Use independent geometry and normal uncertainty for local surface tangent metric; exact vs affine UV error under rotation, zoom and stereo. Add filtered texture sampling with UV footprint derivatives before GPU adoption.
3. Native SHARP functional roles and subject-only replacement with protected background, compare against SHARP at identical camera/geometry. Never just concatenate surfaces.
4. Canonical MHR attachment and UV mapping, including deformation gradients, seam and visibility confidence. Keep individual HD surface offsets; MHR is a structural prior, not identity truth.
5. UE5 textured shader using continuous photo UV, then canonical atlas and residual normals. Evaluate licenses before importing external kernels. PBR separate from photographic unlit mode.
