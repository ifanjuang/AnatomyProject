# Dev14.21 — Hybrid Gaussian transport (CPU reference)

Opt-in `--human-method ray-hybrid-transaction` with `--human-fusion screened-guarded`.
The existing ray transaction remains available and the historical default is unchanged.

## Design

The existing guarded radial map F(x)=x f(x) has analytic Jacobian
J=f(I+x grad(log f)^T). The affine rule transports the covariance square root J R diag(s).
The nonlinear rule estimates the mean and covariance with six equal positive-weight axis nodes ±sqrt(3)e_i; eight equal-weight corners independently test the moments. Both rules match a standard Gaussian's first two moments, but neither certifies a nonlinear approximation or the Gaussian's infinite tails. The source and target 2-sigma projected supports must pass admission before transport; the moved primitive is checked again after transport. Excess nonlinearity, moment disagreement, bad conditioning or crossing the camera leads to identity rather than flattening. The existing raster transaction must also approve the entire candidate. Identity preserves original scale order and quaternion.

Thresholds (experimental): affine tolerance .035, nonlinear tolerance .25, moment disagreement .10, maximum relative condition factor 3. No new primitives, opacity changes, or SH rotation. The source image and expected rendered Z are not independent ground truth. Only full admission is currently used. Large/thick/hidden primitives may be rejected.

Research: NVIDIA 3DGUT (CVPR 2025, https://research.nvidia.com/labs/toronto-ai/3DGUT/) uses sigma points for nonlinear projection; our transport is a distinct 3D radial deformation and independently tested against Gauss-Hermite integration. No third-party code copied. CPU NumPy/SciPy reference, no real CUDA/model/Windows validation.
