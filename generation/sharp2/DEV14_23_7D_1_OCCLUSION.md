# Dev14.23.7D.1 — transaction hardening and continuity diagnostic

Base: 3deb360 (7D). No new engine dependencies, no new Gaussian generation,
no geometry publication as a qualified reconstruction.

- Candidate-level log-moment gate runs inside the existing strength search;
  rejection tries lower strengths from the same immutable similarity baseline.
- Protected source-view support uses frozen masks. Pointwise log-depth and
  alpha limits prevent a rare large error disappearing in a P95 statistic.
  Alpha outside admission includes background. Limits are experimental,
  not calibrated physical tolerances.
- The accepted single-view candidate gets an additional diagnostic
  `native_transport.deformation_audit`. Same-layer LHW native grid edges
  are only candidates for connectivity. Both rows must have source-view
  contribution, no large depth jump, no steep/ambiguous axial change relative
  to ray spacing, and overlapping directional two-sigma native support.
  Native depth jumps and ambiguous steep surfaces are counted separately,
  not bridged. Different layers are never connected by this diagnostic.
- Report new directional 3D support gaps and projected pair gaps at yaw
  0/-15/+15 degrees about a fixed median-depth pivot, using projected
  covariance. Both geometries use identical virtual cameras. Only initially
  overlapping projected pairs inside the image are compared. Pair gaps are
  neither raster holes nor true visibility; another Gaussian may cover the
  pair. Occlusion, grazing surfaces, and previously unseen parts remain
  unknown. No novel-view geometry is inferred from this diagnostic.
- The pair diagnostic is report-only, not an automatic rejection or repair.
  No topology change, interpolation across occlusion, or gap filling. True
  surface connectivity, perspective raster visibility, normal thickness,
  full Jacobian audit and independent-view validation remain future work.

Targeted regression includes pointwise protected corruption, background
alpha leakage, strength retry, same-layer depth discontinuities (including
small fractional jumps), separate layers, unobserved rows, and a radial
movement that preserves the source projection but separates a native pair
at oblique angles. Native Windows/CUDA qualification remains mandatory.
