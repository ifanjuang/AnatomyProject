# Dev14.20.5 — Graph multigrid preconditioning

Based on Dev14.20.4. This release consolidates the screened solver, not the complete 14.20 roadmap. Legacy remains the default human fusion; the experimental screened-guarded mode now defaults to multigrid PCG. No new required dependencies.

## Prior research and reuse decision
- NVIDIA AMGX: https://github.com/NVIDIA/AMGX — established GPU AMG library. Optional backend candidate; native CUDA build/deployment and CSR assembly have not been tested on our Windows/Python environment. Not installed or vendored.
- pyamgx: https://pyamgx.readthedocs.io/en/latest/ — existing Python binding, not currently a project dependency.
- Matrix-Free Multigrid with Algebraically Consistent Coarsening on Adaptive Octrees (April 2026): https://arxiv.org/abs/2604.18886 — relevant principle of algebraically consistent coarse systems, but a different 3D problem. No performance numbers transferred to Sharp2, no source copied.
- Mixed-Precision Coalesced Matrix-Free Multigrid with Vertex-Patch Smoothing (October 2026): https://arxiv.org/abs/2610.31496 — candidate future precision/performance research, not implemented.

## Implementation
The fine objective and admitted edge graph are unchanged. Each IRLS linear system is A = I + D^T W D. New graph_multigrid.py constructs coarse anchored graph operators P^T A P. P is piecewise-constant injection only on complete 2x2 aggregates connected by all four internal positive edges. Odd borders and disconnected aggregates are handled by fine smoothing instead. Crossing weights are summed; edges to unrepresented nodes contribute to the coarse anchor diagonal. Inactive coarse nodes have identity and no transfer. P^T restricts by sum. A symmetric V-cycle (two damped Jacobi pre/post sweeps, twelve on final level) serves as a linear SPD preconditioner for CG; the exact fine residual remains the convergence criterion. No new cross-component coupling from aggregation. The original Jacobi preconditioner remains available, and nonconvergence retains the original depth. Final clipping and fixed IRLS count retain prior limitations.

Preset schema v1 now accepts `overrides.preconditioner` = `multigrid` (default) or `jacobi`. Missing key remains backward compatible. Reports include preconditioner and hierarchy levels. Enhanced cache implementation digest now includes solver, presets, sampler and deformation-field modules. No UI change.

## Benchmark
`python benchmark_screened_solver.py --sizes 64 128 256 512 --device cpu` or `--device cuda` (requires installed CUDA Torch). JSON includes times, convergence, iteration counts, log-depth slope, and peak allocated CUDA memory when applicable (not total reserved memory). BENCHMARK_MULTIGRID_CPU.json records the current CPU run. Synthetic planar reference 2m, normal (.2,0,-1), f=width, balanced, 1024 maximum iterations for both methods. On 512^2: 712 vs 30 first IRLS iterations, nearly identical log-slope. Earlier 1024^2 CPU exploration: 148 iterations for multigrid and slope 0.01094605, convergence at relative residual 1e-4; no same-resolution Jacobi comparison. Small grids may run slower with multigrid despite fewer iterations. Coarsening and numerical precision limit convergence on larger or fragmented grids. No claim of resolution-independent iteration count, UHD readiness, CUDA acceleration, or photometric improvement.

## Verification
New tests: Galerkin identity and adjoint on odd masked grids (active coarse subspace), symmetric positive operator, no coupling between disconnected components, agreement with independent SciPy sparse direct solver, FP32 512 regression, conditional CUDA parity. Full CPU suite 416 passed, 12 skipped. GPU/Windows/model inference not executed. No new dependencies, no GitHub modification.

## Remaining work
True metric/native multiresolution field hierarchy, uncertainty weighting, independent BiNI comparison, IRLS convergence and bounded optimization, GPU profiling/precision scaling, Enhanced photometric/geometry transaction, preset GUI, transport and densification. The multigrid hierarchy is a solver preconditioner, not a physical multiband geometry representation.
