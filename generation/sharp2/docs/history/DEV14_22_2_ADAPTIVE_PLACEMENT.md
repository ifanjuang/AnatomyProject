# Dev14.22.2 — Curvature-guided placement pilot

## Research reviewed before implementation
- DC4GS, NeurIPS 2025: directional consistency and split placement. https://github.com/cgskku/dc4gs
- SAD-GS, SIGGRAPH 2026: multiscale structure tensors and per-axis frequency violation. https://vcai.mpi-inf.mpg.de/projects/SAD-GS/
- ACD-GS, NeurIPS 2026: second-order depth cues for adaptive density. https://arxiv.org/abs/2610.39399
- Opacity-aware density control (December 2026): https://www.sciencedirect.com/science/article/abs/pii/S016786552600351X

These concern training rather than our one-view refinement. No external code copied; reuse the native geometry sampler, covariance moments, child orientation and transaction infrastructure. No new dependency.

## Opt-in interface
`refine-topology.ps1 -Job <job> -Operation split -SplitPlacement adaptive -SplitFraction 0.5 -ChildNormals adaptive`
Python: `--split-placement adaptive`. Fixed remains the default. SplitFraction is the reference fraction, not a hard cap in adaptive mode. Candidate fractions are base, min(0.8, 1.25*base), 0.5*base. No effect on merge.

Four tangent directions: dominant projected covariance axis, orthogonal tangent axis and their two diagonals. Probe both child centers for each direction/fraction (24 samples per parent). Sampling uses the native camera and inverse-depth sampler; require both normals and depth, within 0.03 log-Z of centers, normal agreement with parent axis within 25 degrees, projected center separation >=2 native pixels, and paired normal turn <=16 degrees. The direction uses the largest admissible resolved probe's turning angle divided by its covariance-normalized fraction (minimum signal 1 degree). Select fraction closest to 8 degree turning angle. Thresholds are experimental, not calibrated; this is not a continuous curvature estimator or a guarantee of surface membership.

Children retain the exact same moment-preserving rank-one covariance downdate with optional differential orientation. No depth snapping. Each proposal is independently footprint-checked. If evidence is insufficient, use fixed policy subject to the same previous admission gate. If adaptive placement fails post-check, attempt fixed proposal if admissible. Renderer gate can reject adaptive orientation, then shared orientation, then fixed placement. Reports distinguish generated adaptive proposals from post-admitted and selected transaction profile. In mixed batches the fallback retains adaptive entries where the fixed alternative failed admission. No real novel-view ground truth.

The synthetic Y-curved surface has dominant covariance axis X. For curvature coefficients 2,8,12 in Z=2/(1+k*y^2), chosen fractions 0.625,0.5,0.25 respectively, direction Y. Flat, missing, or very high curvature without admissible probes returns no adaptive plan. Scale and resolution tests compare selected direction/fraction on this scene. The native sample path uses PyTorch; eigensystems/decision logic remain NumPy CPU. No GPU runtime benchmark; the CUDA parity test is conditional. Parent ranking remains photometric; no frequency tensor, external normal map, true multi-scale surface fit or neighbor-based placement yet. Still Direct GS SH0, one view and mock renderer for tests. Enhanced integration, GPU port of proposal math, real renderer validation remain pending.
