# Dev14.22.1 — Moment-constrained child orientation

## Research before development
- [DC4GS (NeurIPS 2025)](https://proceedings.nips.cc/paper_files/paper/2025/hash/28a46044775d97a4efcbcf14e7f13209-Abstract-Conference.html): directional consistency for adaptive density control, optimized split locations during training. Reuse the directional principle, not the training algorithm.
- [ACD-GS (October 2026)](https://arxiv.org/abs/2610.39399): second-order depth cues for curvature-aware density control. This pilot uses independently observed child normals, not the paper's densification criterion.
- [Structure-aware densification](https://visrep.rwth-aachen.de/publication/062/): multi-scale frequency analysis and anisotropic subdivision, relevant for future candidate ranking and photometric refinement. Not implemented here.
No external code copied and no mandatory dependencies added.

## Method
The existing tangent split produces two equal-surrogate-mass children at mu +/- d with shared covariance B=C-dd^T. Independently sample native depth-derived perspective normals at the actual child centers using GeometrySampler (inverse-Z, discontinuity-aware, angular coherence). Reject missing or distant samples (0.03 absolute log-Z difference). No center displacement toward a predicted surface. For each child compute a shortest-arc rotation of B toward its local normal axis, T0/T1. Let D=(T0-T1)/2. Use B +/- tD, where t is bounded by the spectral norm of B^-1/2 D B^-1/2 (cap 0.65). This preserves the equal-mass mixture covariance and guarantees SPD before encoding. Recompute opacities using the existing volume/optical-thickness surrogate. Check post-encoding mass and covariance in whitened coordinates, distinct minor axes, non-worsening angular errors for both siblings, and at least 0.1 degree total improvement. Back off t or retain B if constraints cannot be satisfied. Sign of the normal axis is immaterial. Parent normals still gate eligibility; depth-derived child normals are not independent geometric truth. A common rotation cannot generally be obtained with exact moment conservation and fixed offsets.

Both shared and adjusted proposals are subjected to the existing footprint and surface checks, then paired raster validation. Retain the exact post-checked arrays, rather than regenerate them before the transaction. If a valid shared proposal exists, it can be tried as fallback after a rejected adaptive proposal. At most six candidate batches. Report records observed/oriented groups (proposals, not necessarily accepted), proposal profiles, selected proposal and attempted statuses. Persistent checkpoint remains authoritative for full lineage. Original PLY unchanged; no automatic chaining. Defaults: fraction 0.5, child normals adaptive, opt-in topology worker only; shared mode reproduces the previous covariance strategy. The fraction is defined in inverse covariance metric, not a distance in pixels.

## Usage
```powershell
.\refine-topology.ps1 -Job 'Q:\Inputs\example_Sharp2\job' -Operation split -SplitFraction 0.6 -ChildNormals adaptive
```
`-ChildNormals shared` uses the common covariance. CLI equivalents: `--split-fraction .6 --child-normals adaptive`. Range >0 and <=0.8 (PowerShell lower bound .001).

## Validation and limitations
457 passed, 13 skipped, CPU, 20.96 s (21 targeted tests, 12 additional). Synthetic parent scale [0.04,0.02,0.004] m, fraction .6, symmetric normals at +/-5 degrees: residual 0.313094 degrees per child; at +/-10 degrees residual 5.313094 degrees. Maximum relative covariance Frobenius error in the four reported tests (1,5,10,20 degrees) 1.02e-7; maximum relative surrogate mass error 7.14e-8. These values apply to that synthetic setup only. Integration tests exercise actual PLY export with a mock renderer, including rejected adaptive and accepted shared fallback. No CUDA execution, actual image improvement, native Enhanced, external normal guidance, or Windows execution established. Child proposal moment math remains NumPy/SciPy CPU, native map sampling PyTorch CPU/CUDA. No real multiview/VR guarantee. Native Enhanced support remains a separate future task.
