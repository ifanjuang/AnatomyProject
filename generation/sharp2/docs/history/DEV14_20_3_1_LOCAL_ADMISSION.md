# Dev14.20.3.1 — Local admission and comparable depth evidence

## Scope
This is a consolidation of 14.20.3, not the native-grid sampler (14.20.4). Default `legacy` and explicitly unguarded `multiband` remain unchanged. `multiband-guarded` now requires the existing global pointmap/reprojection and scale gate AND a per-pixel local admission map before graph fusion. Manual calibration is unchanged.

## Prior art reviewed before implementation
- Kornia guided and joint bilateral filtering: https://kornia.readthedocs.io/en/stable/filters.blurring.html . Useful primitives, but guide-based filtering alone does not provide hard local admission or isolate an explicitly rejected source sample.
- HIFI-DC, confidence-weighted fidelity and multiscale normal guidance: https://www.sciencedirect.com/science/article/pii/S0262885626001319 . Related depth-completion problem; not direct evidence of quality on monocular human priors.
- Perspective-Aware Fusion of Incomplete Depth Maps and Surface Normals: https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/ell2.70573 . Perspective log-depth fidelity and normal gradient constraints support the later solver design. No code copied. No new dependency required for this gate.

## Algorithm
1. Existing regional global agreement estimates one relative log-scale; it never fits a spatial warp. Reject globally incompatible or unverified pointmap guidance.
2. Local absolute aligned log-Z error e=|log(human)+log_scale-log(reference)|. Hard reject e>=0.20. Soft smoothstep taper between 0.08 and 0.20.
3. Evaluate contextual error after 4 and 16 symmetric graph-diffusion iterations; graph excludes hard-rejected pixels and edges with depth jumps in either map. Max over contextual fields; taper between 0.08 and 0.16. Use minimum of native and contextual weights. These are native-pixel diffusion scales, not metric/angle-invariant scales. Thresholds are experimental, not statistically calibrated confidence.
4. Zero-weight samples are removed before fusion graph assembly. Soft weights reduce graph conductance and update magnitude. Less than 128 admitted pixels preserves reference. No per-region recalibration, no invented geometry in unknown pixels.
5. For normals, use shared perspective stencil comparison in bounded batches (65,536). Require a valid 4-neighbor stencil in admitted region and agreement (unsigned axis angle <=45 deg) with at least one depth prior. Reject unknown and locally contradictory normals; keep sparse global comparison for reporting only. Raw uncertainty is not calibrated/weighted. Normals at the image boundary are unknown. This does not certify geometric correctness or distinguish all appearance normals.
6. Engine exports `human/<frame>.admission.npz` after an admitted guarded run, with depth_weight, optional normal_admitted, RGB and guidance digests, and reference K. Report records artifact digest. Cache fingerprint includes the new module. The fusion protection applies to the depth raster; subsequent Gaussian transport/raster optimization can still change individual primitives near the protected region. Full Enhanced transaction remains future work.

## Regression case
128x128 reference at 2 m; a globally scaled candidate (x3) contains an 8x8 patch with twice the correct depth. Prior global gate accepts the map. Old multiband with the same log-scale produces 2.4428055 m at the patch center (maximum absolute error 0.4428055 m). The new gate rejects 64 pixels; the entire output equals reference exactly (maximum error zero). A separate test checks that an excluded patch cannot seed neighboring updates even without a sharp edge. Small valid corrections remain possible. Normal test rejects 16 contradictory pixels while retaining corroborated normals elsewhere.

## Common depth benchmark
`benchmark_depth_sources.py` compares already aligned metric axial-Z maps. It does not infer a model or convert arbitrary depth representations. Pack explicitly declares the camera and image correspondence, checks any existing metadata and preserves valid/alpha masks. This declaration is not evidence that the underlying inference really used the given camera. The comparison rejects inconsistent image hashes, K and raster sizes, uses the intersection of valid support across ALL sources, and reports individual coverage. No fitted scale or resize. Reports AbsRel, RMSE, log RMSE, delta1, median log ratio and adjacent jump F1 (exact neighboring pair comparison; not a benchmark boundary F1 with spatial tolerance). Reference is a prediction by default; `--reference-kind declared_ground_truth` is a declaration, not independent verification. No ranking by truth unless a real independent ground truth is supplied.

Example from the worker environment (replace paths and the 1500 px example with actual effective focal on the processed raster):

```powershell
python benchmark_depth_sources.py pack rgb.png dp2.npz dp2-aligned.npz --focal-px 1500
python benchmark_depth_sources.py pack rgb.png moge_z.npy moge-aligned.npz --focal-px 1500
python benchmark_depth_sources.py compare rgb.png dp2-aligned.npz report.json --candidate MoGe=moge-aligned.npz
```

MoGe, InfiniDepth and other engines can be compared after explicit conversion/alignment of their outputs. No native new predictor inference or provider switching integrated in this version. All arrays must use the exact processed RGB raster, not an arbitrary original resolution. Preserve native output metadata separately. Real data, CUDA/VRAM, Windows, model runtime, photographic metrics, and metric-scale pyramid are still unvalidated. CPU-only regression suite and conditional CUDA tests included.
