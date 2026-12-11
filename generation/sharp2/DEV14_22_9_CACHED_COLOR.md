# Dev14.22.9 — Cached local color solver (experimental)

## Scope
Direct GS / SH0, fixed geometry, opacity, camera, black raster background. Opt-in `-Contextual -ColorSolver cached`, preferably with `-LossAware` (1–4 selected primitives). Adam default and prior direct solver remain available. No change to native Enhanced or installation profiles.

## Method
For the selected rows, render black and white while keeping all other colors unchanged. Their difference identifies support across the entire dense evaluation image (including outside the foreground). Recover up to three compositing columns per basis raster by placing one unit color in each distinct RGB channel. For four selected rows a second basis raster is needed. If gsplat 1.6 sparse capability is available, use the existing packed projection from the white render, `prepare_sparse_colors` and all overlapping/occluding contributors; otherwise gather basis columns from dense renders. Cache exists only inside one fixed-geometry proposal, never across topology edits or camera/opacity changes. No dependence on an approximate ROI inferred from center position.

The small Gram matrix and RHS are accumulated in FP64 batches of up to 65,536 pixels on the current device. Enumerate at most 81 active sets of the RGB box-constrained quadratic on CPU in FP64, preserving invisible rows. The ridge term uses the same visibility-adapted regularization as the existing direct/Adam modes. The result is checked against independent dense renders of the initial and fitted colors, alpha and support, and existing `improves` checks. Final paired full-scene transaction checks remain unchanged. The cache is guarded by a 128 MiB estimate for local temporaries, not a bound on all worker VRAM. More than four selected rows or detected parity mismatch falls back to matrix-free direct fitting. Unexpected native kernel failures propagate and do not publish a candidate. The reported dense call counts exclude subsequent transaction rasterizations.

## Research
- gsplat sparse layout and raster API: https://github.com/nerfstudio-project/gsplat/tree/512d366b67073d77ca099ede742683c165dfc23b ; reference implementation https://docs.gsplat.studio/main/_modules/gsplat/cuda/_torch_impl.html
- Instant Colorization of Gaussian Splats, https://arxiv.org/abs/2604.17155 ; https://github.com/dlieber01/Instant-Colorization-of-Gaussian-Splats . Our local coupled box-constrained fit uses compositing columns, not a port of their algorithm.

## Use
`refine-topology.ps1 -Job <job> -Operation split -Contextual -LossAware -ColorSolver cached -FitSteps 32 -LocalGroups 8 -MaxNew 12 -SplitPlacement multisource -MaxMP 1`

`benchmark_direct_color.py --device cuda --steps 32 --output benchmark_gpu.json` compares Adam, direct, and cached. The cached fit uses sparse basis if available; check `cache_mode`, `sparse_calls`, `cache_fallback` and actual render call counts. `FitSteps` applies to the fallback iterative solver, not the small active-set enumeration. Use the validated modern worker for gsplat 1.6. CPU tests exercise numerical EWA composition and an injected gather-based sparse adapter; they do not prove native CUDA parity or acceleration. Native `test_native_sparse_cached` requires CUDA and sparse API. Do not equate synthetic target recovery with independent photo/novel-view quality. Dense black/white and validation still incur whole-image raster costs; geometry and opacity optimization and Enhanced integration remain pending.
