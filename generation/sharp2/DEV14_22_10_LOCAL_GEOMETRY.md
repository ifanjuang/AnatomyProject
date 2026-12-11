# Dev14.22.10 — Bounded local geometry pilot

Optional Direct GS SH0 loss-aware topology extension. This is not the native Enhanced integration. No new runtime dependencies. The previous behavior is unchanged by default.

## Design

Recent 3DGS2/3DGS-LM and matrix-free LM-IS motivate separating variables and limiting local updates, but this pilot is not an implementation of those solvers. It uses a single differentiable RGB gradient with the current colors fixed, then re-solves the colors with the selected existing solver. No new rasterization kernel. Sources: https://doi.org/10.1145/3721238.3730687 ; https://vcai.mpi-inf.mpg.de/projects/LM-IS/ ; https://proceedings.mlr.press/v306/hsiao26a.html .

For each selected parent and the best already admissible split (if any), generate at most three variants: joint, half joint, position only. The displacement is projected onto the plane tangent to the independently observed depth normal, capped at 0.25 in the initial covariance Mahalanobis norm. Tangential scale log changes <= 0.12 (shortest axis always frozen, axes with absolute normal dot > 0.45 frozen). Opacity logit change <= 0.15 within safe opacity interval. Quaternions fixed. Per-block gradient scaling is heuristic, not second-order or an exact trust-region solution. No claim of metric reconstruction improvement from RGB alone.

All neighbor contributions remain in the rasterizer. Surface evidence is recomputed for the edited subset, at the midpoint and endpoint; this is a sampled guard, not a proof over the continuous swept footprint. Existing depth, local RGB, coverage, gradient and cumulative R0 gates remain unchanged. The unmodified parent/split alternatives compete with the refined proposals using the same MSE utility and primitive cost. Original PLY is not modified. Child initialization preserves moments, subsequent bounded geometry does not. IDs/lineage are retained. Color cache is rebuilt at each geometry variant. Only one proposal step per seed, no global optimum. Dense render/gradient still needed for geometry; sparse path only for color when available. External normals are not used to drive displacement in this pilot.

## Usage

```powershell
.\refine-topology.ps1 -Job "Q:\Inputs\example_Sharp2\job" -Operation split -Contextual -LossAware -GeometryRefine -ColorSolver cached -FitSteps 32 -LocalGroups 8 -MaxNew 12 -SplitPlacement multisource -ChildNormals adaptive
```

Without `-GeometryRefine`, unchanged. `-MaxNew 0` permits parent optimization only, including the optional bounded geometry. No Windows/CUDA run in this release.

## Tests

Reference EWA raster (CPU): displaced one-Gaussian target, position-only candidate reduces MSE from 9.63725528709559e-5 to 3.933764000347904e-6 while keeping z fixed. The same candidate is rejected if the full-image depth prior demands coverage it cannot preserve. Joint variants can be refused for alpha loss. End-to-end Direct GS test: four-child shared baseline utility 0.00011726085380417226, half-joint variant 0.00011829025787135008 (including unchanged count penalty), accepted. Target images synthetic and generated with the same reference raster. No claim of speedup or real-photo/novel-view quality. Test tilted plane, non-selected rows, trust bounds, missing gradient, invalid normals, rollback.
