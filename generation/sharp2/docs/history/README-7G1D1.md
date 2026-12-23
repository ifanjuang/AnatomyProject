# Sharp2 Dev14.23.7G.1D.1 — subject-relative relief

Incremental patch against 7G.1D (`9f95324`). This is diagnostic only. No native PLY, model weights, renderer, production pipeline or environment changes. The next steps (normal integration, local anatomical-region scales, MHR registration, layer associations and SHARP injection) remain separate.

## Algorithm

Keep the original Sapiens-first relative-scale agreement gate. Estimate a robust projected subject span from the central 96% of foreground pixel mass in each axis, taking the shorter normalized camera-plane span (`min(width/fx,height/fy)`). This is a relative support proxy, not a measured anatomical dimension. Only centered or offset pinhole cameras with zero skew are supported by this mode. Preserve the legacy mode for controlled comparisons.

Reuse the cut graph and existing screened multigrid PCG. For the residual `log(DP2) - log(scaled Sapiens)`, solve two screened lowpass systems `(I + L_sigma)x = residual`, where `sigma_x=fx*span*fraction` and `sigma_y=fy*span*fraction`. The difference of the two lowpasses is a band-pass, not an unrestricted highpass. Fractions default to 0.005 and 0.025; these are experimental values, not anatomical measurements. The local admission context uses the same normalized lengths. No rejected edges are bridged. Solver convergence is checked and failure falls back to the scaled Sapiens base. Screening lengths beyond 256 pixels are explicitly rejected rather than silently clamped.

Bound the axial displacement by 1% of the projected reference length (`median scaled Z * span`), in addition to the legacy maximum log correction. A common rescaling of both sources rescales this cap identically. It is not a certified millimetre bound, a normal-displacement bound or a local facial-feature cap. Keep the existing normal-stencil pruning transaction. The gate is still a compatibility check, not a normal-integration solver or independent truth. In particular, edge jump thresholds and finite-difference stencils are still raster-dependent. This change improves band scaling, not exact invariance of all the pipeline.

## Synthetic check

Fixed normalized camera, constant base 3.6 relative units, five sinusoidal cycles across the raster, log amplitude 0.006, identical strength; projection coefficient measured in the central 70% x 70%. Values are fractions of the input log-relief amplitude, not accuracy or image quality.

| Raster | Legacy | Subject-relative |
|---|---:|---:|
| 64 x 64 | 26.921% | 16.979% |
| 128 x 128 | 8.772% | 17.149% |
| 256 x 256 | 2.353% | 17.021% |
| 512 x 512 | 0.599% | 17.031% |

Nine new CPU tests cover scale response, frequency rejection, relative cap, common scale, discontinuity cuts, constant preservation, solver rejection, normal conflict and fp32 convergence. Existing HD round-trip test now covers the comparison mode. Targeted result: 33 passed, 3 skipped. Full suite printed 100% progress without failures; the process timed out before the final pytest summary, so no successful full-suite exit is claimed.

## Qualification

Follow README-7G1D.md to produce the sealed HD context and independent DP2, Sapiens2 pointmap, mask and optional normals. Use the same exact RGB, camera and source model revisions for both modes. No further model installation is required for this code change itself.

```powershell
cd Q:\GS_Tools\Sharp2
$worker = "$PWD\.sharp2-worker-py313\Scripts\python.exe"
& $worker -m pytest -q test_subject_relative_detail.py test_anatomy_detail.py test_hd_anatomy.py test_graph_multigrid.py test_local_admission.py
# Reuse $ctx and $root from the successful README-7G1D evidence run.
& $worker .\qualify_hd_anatomy.py $ctx "$root\dp2-l\evidence.npz" "$root\pointmap.npz" --mode both --output "$root\comparison-d1-$(Get-Date -Format yyyyMMdd-HHmmss)" --device cuda
```

Once aligned normals are available, repeat with `--normals "$root\normals\evidence.npz"` and a new output directory. Both mode generates legacy and subject-relative maps; the normals argument adds a gated version of each. The default is subject_relative in the HD qualification only. Existing `anatomy_detail.propose()` and other callers retain legacy defaults. Verify report status, convergence, projected span, source resolution and actual relief. Compare at 1 and 4 MP first, before attempting native 15.9 MP. Beware of the memory and run time of the multigrid solve on dense HD grids. No actual GPU/Windows test here. No claim of better likeness until the real rendered comparison.

## External-depth interpretation in SHARP

Sharp_Depth_Injection (https://github.com/gitcapoom/Sharp_Depth_Injection) is an existing external-depth composer approach; its documented input is aligned axial Z, not necessarily independently correct human geometry. Keep this as an injection ablation, not the default. Distinguish SHARP native, composer remap (Grade), upstream decoder injection (not implemented here), and selective post-transport. Never equate layer index with physical surface membership. Only proceed with the actual Gaussian transport after anatomical source comparisons and layer audits support it.
