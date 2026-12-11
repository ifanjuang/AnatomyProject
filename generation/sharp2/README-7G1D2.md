# Sharp2 Dev14.23.7G.1D.2 — independent direct anatomy RGB reference

Additive diagnostic patch against `750660d` (7G.1D.1). No existing SHARP model, production exporter, workers or fusion code modified. This is a visible-surface initialization, not a trained 2DGS rasterizer, not a complete avatar or a claim of improved likeness. Based on surface-oriented Gaussian splats (see https://turandai.github.io/projects/gaussian_surfels/ and https://openaccess.thecvf.com/content/WACV2025/html/Turkulainen_DN-Splatter_Depth_and_Normal_Priors_for_Gaussian_Splatting_and_Meshing_WACV_2025_paper.html ).

`direct_anatomy.py`: aligned axial Z backprojection, one Gaussian per sampled visible pixel, edge-aware finite differences, optional corroborated external normals, tangent-plane ray differential and SVD to set anisotropic footprint, finite thickness, explicit count/stride, RGB sampled without texture-to-depth conversion. PLY SH0 sRGB, log scales, logit opacity, WXYZ, +Z forward. Standard scalar 3DGS PLY without SHARP-specific metadata; exact K and coordinate convention in root report. Inferred geometry is not validated metric geometry. Opacity/sigma are initialization heuristics; matting alpha > .8 excludes uncertain hair and transparency rather than reproducing them. Neighbor checks protect normal estimation, not a guarantee of zero splat bleeding. Fixed stride is a diagnostic only; not adaptive densification. No novel-view colors or backside invented. Export can be large (56 bytes/row plus header); count is bounded explicitly. RGB comes from the actual HD context grid, not necessarily native camera resolution. `--max-mp 0` at HD preparation uses native grid, subject to model/VRAM admission.

## Windows sequence

After preparing HD context and raw Sapiens pointmap as in README-7G1D.md (axes independently verified; no DP2 required for the first command), from Sharp2:

```powershell
$worker = "$PWD\.sharp2-worker-py313\Scripts\python.exe"
& $worker -m pytest -q test_direct_anatomy.py
& $worker .\qualify_direct_anatomy.py $ctx "$root\pointmap.npz" --output "$root\direct-sapiens" --stride 2 --device cuda --render --native-sharp
```

The PLY is `direct-sapiens/sapiens_rgb/surface.ply`. Use `--stride 1` for the whole admitted pixel grid when within the explicit 2M sample budget. `--device cuda` affects preparation; export is CPU; `--render` uses gsplat CUDA. Omit render and native-sharp to export without gsplat. No dependencies installed by this script. If camera audit rejects, stop and inspect camera.json. Native SHARP render is read-only and optional, requires --render. It uses the same HD raster K; its estimated raw scale is not aligned to Sapiens, so orbit comparisons must account for scale and pivot. No source file overwritten.

After qualifying HD anatomy with DP2 (as in 7G.1D.1, default subject_relative):

```powershell
& $worker .\qualify_direct_anatomy.py $ctx "$root\pointmap.npz" `
    --maps "$root\comparison\unconstrained\maps.npz" `
    --output "$root\direct-ablation" --stride 2 --device cuda --render --native-sharp
```

Optionally use the `normal_gated/maps.npz` variant and `--normals "$root\normals\evidence.npz"` (separately verified axes and aligned grid). This adds a standalone Sapiens+external-normal reference. Matched variants use common valid input depth support; tangent/grazing gate can reject different rows, check sample provenance. Sapiens aligned, DP2 and hybrid use shared axis-centred pivot only if relative scale accepted; raw Sapiens keeps its own scale. Native SHARP has separate geometry and scene extent and is not rescaled. Compare source-view RGB/alpha, grayscale diagnostics and yaw ±15/30/45/60 at fixed raster. Grayscale direct variants use a normal-lighting proxy, SHARP constant unlit gray; do not treat them as equivalent photometric shading. All novel views synthetic, not independent evidence. Fusion rollback is respected; no SHARP+hybrid transport yet.

For synthetic CPU visual demonstration (no checkpoints):

```powershell
& $worker .\demo_direct_anatomy.py "$PWD\validation_reports\direct-demo"
```

Returns source PNG, actual tiny CPU reference raster images, PLYs and report. GPU rendering, imported PLY display in LichtFeld and actual Sapiens results remain unqualified. The image is intentionally low resolution because the existing reference renderer is bounded by Gaussian count × pixel count. No remote changes.
