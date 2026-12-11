# Dev14.10 — Human Guard (partial closure)
- Pointmap NPZ optionally carries normals with normal_convention=pointmap_xyz. Transform axes, resample, normalize and mask invalid support.
- Fusion partitions valid pixels by four-neighbor log-depth jumps (0.12 in either aligned estimator); masked Gaussian smoothing within each connected component. This is not semantic segmentation and may still connect surfaces through alternate paths. Sparse graph memory and runtime on UHD are unverified.
- Normal confidence compares smoothed unit vectors at common sigma; missing normals are neutral. Normal disagreement is not independent ground truth.
- Benchmark adds original SHARP on the cached processed PNG with cached focal. Original uses default checkpoint; custom checkpoint parity is not guaranteed. Benchmark still audits files, not photometric quality.
- Existing Grade/Ray modes retained. No native SAPIENS worker, native composer modification, Jacobian covariance, UHD densification or GPU validation claimed. Do not promote automatically.
