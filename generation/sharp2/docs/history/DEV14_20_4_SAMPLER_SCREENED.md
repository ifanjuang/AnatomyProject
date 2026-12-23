# Dev14.20.4 — native sampler / screened fusion pilot

Based on Dev14.20.3.1 local admission. No new required dependencies. Existing legacy fusion default unchanged; raw SAPIENS preparation now uses strict native-grid sampling for all modes. GPU-first PyTorch code tested on CPU only.

## Prior research / reuse decisions
- PyTorch grid_sample: https://docs.pytorch.org/docs/stable/generated/torch.nn.functional.grid_sample.html — explicit coordinate convention; generic bilinear interpolation cannot refuse mixed-depth stencils.
- Kornia camera conventions: https://kornia.readthedocs.io/en/stable/get-started/camera-conventions.html — integer vs half-pixel centres; avoid ambiguous remap defaults. Reuse existing camera_contract rather than introduce Kornia as dependency.
- BiNI reference: https://github.com/xucao-42/bilateral_normal_integration — perspective log-depth, discontinuities, IRLS/CG. Independent reference for future comparison; no source code copied; this solver is not a port or implementation of BiNI.
- PyTorch BiNI implementation: https://github.com/elerac/bilateral_normal_integration_pytorch — candidate independent comparison, not vendored or benchmarked.
- DGC-GS, November 2026: https://www.sciencedirect.com/science/article/abs/pii/S0925231226020217 — sparse-view geometric consistency; not directly validated for our single-image setting.

## GeometrySampler
- Explicit 2x3 reference -> native affine, integer pixel centres, axial Z. Query arbitrary reference UV or camera XYZ with explicit K. Same optical frame only; distortion must already be rectified.
- Four positive-weight taps must all be valid (including alpha > .8). No border extrapolation. Reject span in log-depth > .08; thresholds are empirical and may reject steep continuous surfaces. Interpolate inverse Z, exact for a perspective plane. Normal interpolation requires directed agreement within 45 degrees and renormalizes; unsupported values remain NaN.
- Batch materialization at legacy dense consumer boundary. Native raw SAPIENS is sampled on CUDA in engine.py, CPU by default in standalone sapiens_guidance.py. Native source resolution and affine recorded in sampling_report. This is not a metric LOD pyramid or a general registry of all source grids. Sampling does not certify geometric correctness.
- surface_evidence.py exports additional subpixel center log error. Existing nearest-center evidence and candidate policy are unchanged. Finite footprint bounds still use the existing depth pyramid and sparse normal estimates.

## Screened fusion and presets (14.20.5–6 pilot)
New explicit `--human-fusion screened-guarded` mode retains global projection/scale gate and local depth/normal admission. `--fusion-preset balanced|preserve-detail|structure|normal-detail|path.json` only applies to this mode. JSON schema_version 1, base, overrides. Strict known keys and bounds; controller snapshots resolved settings into job. Profiles are experimental, not calibrated for particular anatomy. CLI only; GUI not updated.

Objective on delta=log(Zout/Zref): quadratic zero-reference anchor, data forcing towards admitted human log residual, graph smoothness of delta, Huber IRLS on perspective normal edge difference residuals. Edge weights scaled by (fx*angle)^2 or (fy*angle)^2: small-angle angular support, NOT physical metric scales, not invariant to arbitrary distortion or occlusion. Fixed edge graph rejects invalid depth or log jumps >=.08 in either source. Matrix-free Jacobi-preconditioned CG, verifies actual residual before success. If nonconvergent or nonfinite, exact original reference returned, no human transport. Final clipping is a safety bound, not a constrained optimizer; reported. Normal uncertainty remains raw/unweighted (no calibrated mapping). IRLS count fixed, not a certified nonlinear convergence criterion. No independent photometric transaction for Enhanced yet. Never confuse numerical convergence with geometric acceptance.

Example:
```
.\run.ps1 "Q:\Inputs\test.jpg" --quality enhanced --formats PLY --focal 0 --human-pointmap "Q:\Guidance\raw.npz" --human-fusion screened-guarded --fusion-preset preserve-detail
```
Preset example in FUSION_PRESET.example.json. Optional `benchmark_human.py ... --screened --fusion-preset balanced` adds new candidate to legacy comparisons (no model inference benchmark run).

## Deformation field (14.20.7 pilot)
Successful screened candidate exports delta_log_z, delta_du, delta_dv, deformation_valid in admission NPZ; existing camera/image/guidance digests remain. Central derivatives only where both adjoining edges are supported by reference, human and result. Derivatives per integer pixel, not metres. NaN unknown. Diagnostic only; not a 3D deformation of hidden layers or a covariance transport input. 

## Tests / limits
CPU Torch 2.10.0+cpu, CUDA unavailable. 411 passed, 11 skipped. FP32 synthetic plane normal (0.2,0,-1), reference depth 2 m, square grid with focal = width; balanced preset. Log-Z difference between quarter and three-quarter columns:
32: .01114560; 64: .01102253; 128: .01097707; 256: .01095836. Relative spread ~1.71% (max/min-1). Legacy on these cases produces near-zero slope. The ideal normal-only plane difference is ~.1, so the new result is still a conservative partial correction. At 512 the default 512 iterations fail, returning original depth; 1024 budget converges at 712 iterations. Strong evidence for need of scalable multilevel preconditioning and profiling before UHD. This is not full 14.20 completion. Still needed: true multi-source metric hierarchy, preset GUI and region adaptation, robust solver scaling and independent BiNI comparison, native model/CUDA/Windows tests, validated 3D field, Enhanced geometric/photometric transaction rollback, real photo/VR benchmark. No GitHub changes.
