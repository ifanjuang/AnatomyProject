# Dev14.20 — multiband depth / normal fusion pilot

Base : Dev14.19.2 GPU Neighborhood. This delivery advances the remaining 14.19
work and implements an opt-in 14.20 prior. It is not a production certification.

## Geometry evidence (HD Direct GS, --hd-visibility)

- A third of the query budget (when possible) is reserved for high normal
  dispersion independently of RGB residual. Dispersion is not metric curvature.
- Pooled Mahalanobis proximity is supplemented by symmetric center displacement
  along each compatible normal, normalized by pooled covariance thickness.
  Tangent-compatible (<=1 sigma) and parallel-separated (>2 sigma) counts are
  separate for GS, depth and external normals. They are proxies, not certified
  surface labels. Incomplete searches remain unknown. No persistent adjacency
  graph or semantic layer identity is inferred.
- operation_evidence.py exports independent RGB total/per-mass and normal
  dispersion priorities, protected footprints, structure candidate and merge
  review flags. Flags are diagnostic only. They are not permission to move,
  split or merge Gaussians. No topology change is performed.

## Multiband prior (Enhanced, single still only)

Use the existing image-digest-bound human guidance NPZ or explicit pointmap:

```powershell
.\run.ps1 "Q:\Inputs\test.jpg" --quality enhanced --formats PLY --human-guidance "Q:\Guidance\aligned.npz" --human-fusion multiband
```

The legacy fusion remains the default. The new flag is passed to the isolated
worker; the resulting fused depth uses the existing Enhanced injection/guarded
ray paths. The original source artifacts are preserved. Fusion happens before
metric calibration. An external prior does not certify absolute scale. Native
SAPIENS inference is not implemented here: inputs must use the existing prepared
contract, with optional signed camera-space geometric normals, not PBR normal maps.

The log-Z residual is aligned with a global median offset on valid human matte
support. A fixed symmetric nearest-neighbor graph rejects invalid samples and
large log-depth differences in either estimator. Explicit stable diffusion at
4,16,64 iterations gives three pixel-scale bands, combined with 0.85,0.35,0.10
weights. Degree and matte taper reduce correction at boundaries. The normal
constraint uses perspective plane ratios across valid edges and a bounded
screened Jacobi solve, anchored to the depth candidate. Normal influence is
limited to 0.02 log-Z; total correction to 0.20 log-Z. Invalid and out-of-matte
pixels are unchanged. No long-range filters cross rejected edges; the global
scale alignment can still couple disconnected regions. Dense graph operations
are Torch CPU/CUDA, with final CPU transfer for the existing cache. The normal
loader checks image digest, dimensions and explicit axes; uncertainty is not
converted into a probability. Fusion weights and diffusion scales are pilot
settings, not optimized or physical-scale adaptive. This is not a full BiNI
implementation, a true UHD pyramid, or independent geometric validation.

## Validation and remaining work

352 passed, 7 skipped (CPU, OMP_NUM_THREADS=1); CUDA unavailable. Synthetic
checks include depth scale identity, cut preservation, normal constraint,
unknown support, tangent vs parallel layers, geometry budget, integration with
the existing simulated HD rasterizer. No actual SHARP/SAPIENS/DP2 inference,
CUDA, Windows, UHD performance or novel-view quality validation. The Enhanced
fusion is opt-in and does not have a new automatic photometric transaction gate.
The CPU GaussianStore is still authoritative. A persistent surface graph,
robust multiscale consensus, calibrated policies and real render validation are
required before claiming complete 14.19/14.20. No dependency added; no code from
external repositories copied. Next: measured GPU tests, then hybrid transport.
