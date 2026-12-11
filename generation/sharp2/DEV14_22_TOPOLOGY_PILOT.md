# Dev14.22 — Transactional topology pilot

## Research before implementation
- [gsplat 1.5.3 strategy](https://docs.gsplat.studio/versions/1.5.3/apis/strategy.html): existing gradient/scale split and MCMC strategies are intended for training loops. Do not directly substitute them for the single-image paired transaction.
- [DC4GS (NeurIPS 2025)](https://proceedings.neurips.cc/paper_files/paper/2025/hash/28a46044775d97a4efcbcf14e7f13209-Abstract-Conference.html): directional splitting is preferable to random placement when local structure is available. This pilot uses the observed depth tangent plane, not DC4GS's training criterion.
- [Opacity-aware density control (2026)](https://www.sciencedirect.com/science/article/abs/pii/S016786552600351X): opacity after splitting is a distinct problem. No external implementation copied.

## Implementation
Reuse `GaussianStore`, `TransactionSession`, `RasterEvaluator`, `surface_evidence`, `contribution_weights` and existing Direct GS camera/color contracts. Separate CLI `refine_topology.py`, optional Windows wrapper `refine-topology.ps1`. Does not overwrite source or alter historical defaults. Native SHARP and SH>0 explicitly unsupported. Only a verified standard Direct GS binary PLY, degree zero and zero placeholder normals, single still image. The PLY does not contain stable IDs: checkpoint is authoritative for lineage and ordering.

For covariance C and depth normal n, choose the dominant axis v of P C P, P=I-n n^T. Child offset d = fraction*v / sqrt(v^T C^-1 v), fraction=0.5. Child centers are mu +/- d, child covariance C-dd^T. For fraction below 1 it is SPD; conditioning and opacity checked. Equal weights preserve first and second mixture moments. The optical-thickness surrogate mass is -log(1-alpha)*product(scales); factor (2*pi)^(3/2) omitted because common. This is a mathematical surrogate, NOT conservation of rasterized opacity or radiance. Merge uses mass-weighted mean and covariance including between-center term. Color mass-weighted; no directional SH. Exact alpha compositing cannot be recovered from moments alone.

Split selection: visible mass, residual, native depth-plane normal and conservative finite 2-sigma footprint; no claim of hidden-surface visibility certification. Merge selection: bounded KD-tree search of admitted points (8 nearest, at most 16*limit queries), covariance, color, normal and axial separation thresholds; incomplete search by design, no global optimality. Parent and child footprint checks. Count cap min(max_edits,max(1,floor(0.02*N))). Three nested batch sizes at most, all tried relative to initial state, stop on first acceptance. Split requires actual source-view MSE gain; merge reduces count with a very small permitted photometric loss. Fixed camera, RGB target, alpha, gradient, expected Z and tile coverage/MSE/Z rules. Regional expected-Z error rule adds 0.003 log-depth tolerance. No novel-view or metric truth claim. All thresholds experimental.

## Usage
```powershell
.\refine-topology.ps1 -Job 'Q:\Inputs\example_Sharp2\job' -Operation split -MaxEdits 128 -MaxMP 1
.\refine-topology.ps1 -Job 'Q:\Inputs\example_Sharp2\job' -Operation merge -MaxEdits 128 -MaxMP 1
```
Each operation starts from the original job PLY independently. It does NOT automatically chain split then merge or replace the job PLY. Output and checkpoint are in a distinct `refinement/topology-*` directory. Only accepted proposals export. The worker writes a report on a normal return; exceptions do not publish a candidate. GPU rasterization and evidence, CPU moment proposals/KD-tree/transaction persistence, transfers for each candidate render. No CUDA execution in this environment. No real scene quality, UHD timings, or Windows execution established. Future: native Enhanced integration, curvature-aware subdivision, per-child normal and color fitting, multi-view diagnostics, optimized GPU topology store.
