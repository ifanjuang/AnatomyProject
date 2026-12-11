# Dev14.23.1 — Bounded local LM proposals

Base: original Git bundle, main `ff878079ad3251f04029f66ea16dd5461176a323`. The 504 archive files matched the restored tree. Original history preserved; no external dependency or source pins changed. Reference CPU run: 547 passed, 20 skipped in 24.71 s.

## Implementation

`local_geometry.py` retains the historical bounded gradient candidates (joint, half, position-only). The opt-in LM path constructs up to three independent normalized block directions (position, tangent scales, opacity) from the existing gradient. It obtains a directional residual Jacobian using central finite differences (step 0.125), with all scene occluders rendered and colors fixed. `local_lm.py` accumulates the small normal system, uses diagonal damping and Cholesky, bounds the step in normalized coordinates, compares actual vs predicted residual reduction, and rejects nonfinite or insufficient-gain candidates. At most six probe renders and two trial renders per local call. The extra residual/J storage is guarded by a 128 MiB estimate (not a total renderer-memory bound). No custom CUDA or JVP/double backward required. This is subspace LM, not full Hessian or exact variable projection.

The existing gradient alternatives stay available; no LM proposal is a commit. Existing topology/color-fit routines refit colors and validate geometry, footprint, cumulative transaction gates and render metrics. Unchanged primitive attributes remain preserved. Orientation and thickness remain fixed. Default stays `gradient` because the CPU benchmark does not establish a speed advantage. No assertion of a novel-view improvement is made.

## Run (Enhanced)

```powershell
.\run.ps1 "Q:\Inputs\test.jpg" --quality enhanced --formats PLY,NPZ --enhanced-topology --topology-geometry-solver lm --topology-groups 8 --topology-max-new 12 --topology-max-mp 1
```

Standalone: `refine-topology.ps1 -Job <job> -Enhanced -Contextual -LossAware -GeometryRefine -GeometrySolver lm -ColorSolver cached -SplitPlacement multisource -FitSteps 32 -LocalGroups 8 -MaxNew 12`. `topology_refinement.json` reports solver selection and probe/trial counts. Revert to `gradient` or omit the option. `validate.py --require-enhanced-topology --smoke-image <image> --topology-geometry-solver lm` run with active worker Python exercises LM and requires nonzero probe count. Migration scripts remain unchanged; LM validation is separate from the default gradient migration gate.

## Tests and benchmark

See `TEST_DEV14_23_1_CPU.txt` and `BENCHMARK_LOCAL_LM_CPU.json`. Run `python -m pytest -q`, `python -m compileall -q .`, `python benchmark_local_lm.py` (see script CLI for output). Benchmark uses numerical CPU alpha-compositing reference, 64x64, one Gaussian, three synthetic cases, PyTorch 2.10.0+cpu, two threads, five repeats. Identical fixed-color RGB objective; includes independent candidate raster, excludes color refit and transaction overhead. LM 12 raster calls vs historical gradient 4; same-budget gradient line search comparator 12. LM lower MSE in joint and small-shift cases but slightly worse on simple shift. CPU median ~14 ms vs ~11-12 ms same-budget gradient line search. No GPU/Windows/model inference or VR test was run. No Windows profile activated. Existing Enhanced single-image DP2 restrictions remain. Native CUDA sparse geometry derivatives/performance, realistic multi-Gaussian scenes, and semantic integration remain open.

## Upstream approach

See 3DGS-LM (https://github.com/lukashoel/3dgs-lm), 3DGS²-TR (https://github.com/rogerhh/3dgs2-tr), and gsplat (https://github.com/nerfstudio-project/gsplat). No upstream solver code imported or new license dependency. Small local systems do not require a global matrix-free CG implementation; finite-difference subspace avoids assuming unsupported rasterizer JVP. The next performance step is a measured sparse/reprojected local derivative contract, and comparison against inexpensive gradient line search under equal budgets.
