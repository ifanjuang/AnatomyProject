# Sharp2 Dev14.23.7G.1D.3 — selective shrink and replace

Incremental against 2961f70 (7G.1D.2). Direct RGB diagnostic branch only. Existing native SHARP and Enhanced topology are unchanged. Existing moment-preserving `topology_moments`, `adaptive_split`, `split_detail`, `contextual_density`, and `loss_aware_topology` remain the future path for SHARP-specific operations; direct sample refinement is deliberately distinct from relocating a trained Gaussian. No publication or independent anatomy validation.

## Policy

One-level nested grid (`--stride` 2/4/8/16) ranks parents by separately evaluated RGB sample contrast and departure from the local tangent plane. The entire cell must have valid depth, common support, alpha >= .95 and bounded relative depth range. Retain the coarse parent when no evidence, budget exhausted, any child fails tangent/grazing validation, or any of the four children fails size guard. Every child has its own actual fine-grid depth, color, normal and local tangent-ray covariance. No texture-to-depth conversion. Actual projected tangent covariance must shrink in every direction (sigma ratio <= .8), normal thickness <= .85 parent. On planar uniform cells the nominal ratio is .5. This is not a continuous moment-preserving split: source samples can shift the local center and raster coverage is not conserved analytically. Unselected rows remain identical. Parent lineage is saved as `parent_uv`, `level`; retained and replaced rows are unambiguous. Parent removal means no accidental coarse/fine duplication. One extra level only; no recursive adaptation or automatic optimization.

When `--render` is set, compare baseline and refined at identical K, orbit pivot, raster and backend. Gate requires full context resolution (max render budget currently 4M pixels), source linear-RGB MSE improvement >=1%, per-view high-alpha coverage loss <=2%, new opaque pixels <=2% relative to baseline high-alpha count, and absolute alpha sum change <=2%. All thresholds are experimental. Alpha sum is image-space coverage, not physical mass. If native source improves but coverage becomes excessive (and no significant coverage loss), try once reducing only new child opacity by factor .9 and re-render. Both candidates remain diagnostic; report `preferred_diagnostic` is baseline unless a candidate passes. Render gate is based on quantized PNGs, not an independent novel view. No proof of geometry accuracy or VR readiness.

## Windows test (existing 7G.1D.2 HD context)

```powershell
cd Q:\GS_Tools\Sharp2
$worker = "$PWD\.sharp2-worker-py313\Scripts\python.exe"
& $worker -m pytest -q test_adaptive_direct.py test_direct_anatomy.py
& $worker .\demo_adaptive_direct.py "$PWD\validation_reports\adaptive-demo-$(Get-Date -Format yyyyMMdd-HHmmss)"
```

Then use the already prepared `$ctx` and `$root\pointmap.npz` from README-7G1D.md. Start with a 1 MP context and a sufficient raster budget:

```powershell
& $worker .\qualify_direct_anatomy.py $ctx "$root\pointmap.npz" `
    --output "$root\adaptive-sapiens-$(Get-Date -Format yyyyMMdd-HHmmss)" `
    --stride 4 --adaptive --max-points 2000000 --device cuda --render --max-render-pixels 1000000
```

For a 4 MP context use `--max-render-pixels 4000000` if VRAM permits. Larger context can export and preview, but gate intentionally cannot pass from a downsampled render. `--maps` and `--normals` work as in README-7G1D2.md; each variant is paired with its own coarse baseline. `--native-sharp` is optional and still only a separate reference. To export without GPU raster, omit `--render`; gate stays not run, baseline preferred. Check `sapiens_rgb/adaptive/report.json` and `sapiens_rgb/adaptive/surface.ply`; if available `opacity_trial/surface.ply` shares adaptive `samples.npz`. Compare color and alpha in all views, and use root report to see `preferred_diagnostic`. Do not replace native SHARP PLY. All outputs live outside the producer job. No installs or remote changes.

## CPU demonstration

Synthetic plane 32x40, constant Z, half with high-frequency color. 80 coarse parents; 40 replaced by 160 finer children; final count 200. No geometric variation introduced by RGB. Raw candidate passes color improvement but exceeds alpha coverage budget at 60 degrees; bounded child attenuation is re-rendered. This deliberately demonstrates why smaller splats alone do not guarantee equivalent opacity. See `demo_adaptive_direct.py` and generated report. Real Sapiens/DP2 outputs, CUDA/gsplat and import in LichtFeld remain to be tested.
