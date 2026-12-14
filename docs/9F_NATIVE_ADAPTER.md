# 9F — Native candidate diagnostic adapter

First real-file bridge after PR #15/#16. Uses the existing 9E compare_native_surfaces.load_candidate, HD context, seals, source mask and native cameras; no second PLY parser, no inference, no source modification or automatic promotion. Only original subject-native SAPIENS and DP2 variants from qualify_native_surfaces.py, not matched/robust, scene, SHARP or MoGe. Do not treat a PLY copied without report and input files as sealed. Local report paths and data stay outside Git.

## Run on existing results (Windows)

From AnatomyProject root, use the existing legacy worker (explicit path) and a NEW output folder outside repo and source inputs. Start CPU, one candidate, a valid crop around the face. X/Y/W/H are actual source raster pixels: choose coordinates from the HD RGB image, not a rescaled preview. No implicit resize. The default full raster is refused above 1 MP; crop explicitly. Example coordinates below are illustrative and must fit the actual image.

```powershell
$py = 'PATH_TO_EXISTING_WORKER_PYTHON'
$report = 'PATH_TO_EXISTING_NATIVE_EXPORT/report.json'
$out = 'NEW_LOCAL_OUTPUT_FOLDER'
& $py .\tools\9f\analyze_native.py --native-report $report --variant sapiens_native --crop 0 0 512 512 --output $out
if ($LASTEXITCODE -ne 0) { throw 'Native diagnostic failed' }
```

For DP2 change --variant dp2_native and use another new output. SAPIENS requires its own recorded implicit camera; DP2 uses the sealed reference K. No borrowed camera or correction of XYZ. CPU resolution is first-order and in native units, not visibility or metric truth. Original source UV determines output subset. Save report.json and diagnostics.npz, with source_row, source_uv, covariance, tangent/normal and sampling arrays. NPZ NaNs mean unknown. JSON stats are finite summaries (pooled axes, not independent metric claims).

## Optional CUDA

First run test_frequency_native.py (four actual CUDA cases, no skips) and gsplat_probe.py as described in [test campaign](9F_TEST_CAMPAIGN_2026-12-15.md). Then repeat the CPU command with --render, a new output directory and same crop. This path is experimental, not locally executed in this PR. All native rows are sent to the rasterizer even when only a crop is evaluated; no false visibility from pre-culling. The integer-center K used in geometric diagnostics is translated by +0.5 for gsplat; native parity of this adapter remains to be verified on actual CUDA. Black background, linear RGB, SH0, packed classic (optional --mode antialiased). No SH/lighting inference. The crop boundary is eroded by the frequency stencil; keep at least 12px extra around desired ROI. Memory caps are input limits, not a guarantee of VRAM; start small. One source observation only, no truth about hidden geometry.

Compare 9F frequency support with resolution per exact PLY row; do not infer anatomy from color or split automatically. If CUDA fails, preserve CPU result and logs, do not upgrade. For a full raster over 1 MP, run separate crops, report them separately; no stitched/global claim. Tiling/halo aggregation, robust variants, SHARP/MoGe and quality gate remain later work.

## Tests

From generation/sharp2: python -m pytest -q test_native_9f_adapter.py test_gaussian_resolution.py test_frequency_evidence.py. Synthetic actual PLY export through existing 9E code, provider-specific K, crop/row mapping, tamper rejection, source immutability, and mocked frequency callback. Actual CUDA and real photos are separate. No dependency changes, no runtime hooks. F_ready=false.
