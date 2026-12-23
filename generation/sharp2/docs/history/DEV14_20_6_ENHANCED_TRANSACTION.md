# Dev14.20.6 — Enhanced ray transaction pilot

## Research before development

- Xiao et al., In Depth We Trust: Reliable Monocular Depth Supervision for Gaussian Splatting, CVPRW 2026: https://openaccess.thecvf.com/content/CVPR2026W/3DMV/html/Xiao_In_Depth_We_Trust_Reliable_Monocular_Depth_Supervision_for_Gaussian_CVPRW_2026_paper.html — selective supervision, not blanket use of monocular priors. Multiview results do not prove monocular SHARP improvement.
- DRGSplat, BMVC 2026: https://research.google/pubs/drgsplat-depth-regularized-3d-gaussian-splatting/ — depth, normals and uncertainty-aware regularization of rendered depth. Retain the idea of rendered-depth diagnostics; no training code imported.
- Apple ML-SHARP source (save_ply and gsplat renderer): https://github.com/apple/ml-sharp — native RGB is linear; save_ply converts to sRGB SH DC for public rasterizers. Inspected mirrored source at https://gitextract.com/apple/ml-sharp; native installed package not exercised. Compare linear native rendering to linearized input rather than comparing it directly with sRGB image values.

## Run (experimental opt-in)

```powershell
.\run.ps1 "Q:\Inputs\test.jpg" --quality enhanced --formats PLY,NPZ --focal 0 --human-pointmap "Q:\Guidance\raw.npz" --human-fusion screened-guarded --fusion-preset preserve-detail --human-method ray-transaction
```

Single still with PLY, no near/far clipping, background removal or refinement. Existing manual focal modes and global scene scale retained. Uses the existing gsplat adapter, no additional mandatory dependency. Existing modes and defaults unchanged. CLI only; native Windows and CUDA untested. The SHARP predictor is released before transaction rasterization. Enhanced output cache disabled for this mode, so a previous PLY cannot bypass evaluation.

## Decision path

1. Run existing guarded fusion, use the original reference for SHARP injection and optional dimension calibration. Save the original scaled DP2+SHARP PLY in human/<frame>.baseline.ply after baseline collapse check.
2. If guidance was numerically applied, require full local depth admission (>= .999), conservative projected 2-sigma finite-ellipsoid support within fully admitted pixels, log depth jump <= .08, center log-Z error <= .08, relative axial support <= .15. The existing surface_evidence pyramid may conservatively reject additional points. This is not exact visibility or an infinite Gaussian support guarantee.
3. Reuse GuardedRay with invalid pixels masked, cap log correction, apply radial similarity (centers and linear scales by same factor, colors/opacities/quaternions unchanged). Trial strengths .5, .25, .125. No Jacobian or sigma-point transport in this mode. Selection computed on unscaled scene, before uniform final scale. No topology change.
4. Reuse RasterEvaluator and TransactionCore, fixed camera (half-integer raster centers), fixed full valid-depth mask, admitted depth target, protected original depth target, RGB in linear space. Require a strict expected-Z log-error gain on admitted pixels > 1e-5, limited photo error, alpha/coverage, per-tile RGB and protected depth loss. Thresholds experimental; source-view checks are not independent geometric truth. Expected Z can include several layers; no guarantee of novel-view quality or correctness. No claim of global deformation continuity: per-primitive eligibility is conservative and may lead to differential motion.
5. Retain original on rejection or evaluator error. Run candidate collapse check before publication. Atomic rename of output PLY, byte-for-byte baseline copy on rollback. Report written after successful PLY publication with source and output SHA256. A rejected or failed raster evaluation is not reported as accepted. Native export can still fail, and job is not a fully atomic multi-artifact transaction.
6. Keep NPZ, MAPS and metric_artifacts depth as the unchanged reference prior (not rendered depth) even on acceptance. Candidate hybrid depth stored independently in human/<frame>.npz (pre final scene scale); transaction and animation reports describe the decision; metric_local row has depth_role. A consumer must not interpret this reference as a measured surface of the accepted GS. Existing external consumers may ignore this new field.

## Verification

- 7 added CPU tests: projected support and hidden-layer heuristic, native linear color conversion, acceptance and rollback on mock raster, attenuation with strict gain, invalid raster rejection, no-admission short circuit.
- Entire suite: 423 passed, 12 skipped. No real gsplat, SHARP, SAPIENS or CUDA inference tested. No Windows UI test. Not a complete persistent GaussianStore transaction; reuses metric and rule engine for a single functional decision. Full multiview validation, metric-frequency hierarchy, uncertainty weighting, native sampler migration, and GPU memory profiling remain open.
