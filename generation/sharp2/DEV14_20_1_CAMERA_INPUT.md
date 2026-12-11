# Dev14.20.1 — Camera input contract

Incremental, backward-compatible CLI for ordinary input. The centered scalar camera remains the native SHARP/DP2 contract; arbitrary calibrated principal points, unequal focal axes, external crops and general distortion maps are not yet wired to these predictors. No claim of metric ground truth is made.

## Camera modes

* `--focal 0` (default): usable EXIF first, otherwise Depth Pro 2 estimates focal in Direct/Enhanced. SHARP Native still requires a resolved focal; lock the DP2 preview focal first.
* `--focal 4500`: manual focal in upright source-image pixels (existing behavior).
* `--focal 50 --focal-unit mm --sensor-width-mm 36`: physical focal and active sensor dimension corresponding to the upright image width. Required, no default sensor width; consider sensor crop and orientation.
* `--focal 50 --focal-unit mm35`: diagonal-equivalent 35 mm focal, approximate for cropped images.
* `--focal 45 --focal-unit hfov`: centered horizontal FOV in degrees. `vfov` and `dfov` also supported.

Manual input overrides EXIF. The LichtFeld panel offers these modes, including the new physical mm field; it transmits the raw unit/value rather than conflating metadata with manual pixel values. Auto remains per-frame metadata resolution for independent sequences. An auto temporal job with inconsistent metadata or returned focal is refused; switch to independent mode or supply a fixed manual focal as appropriate. Known focal remains required for Brown rectification; Brown currently supports only single images.

Metric calibration remains separate: `--metric-scale` scales the scene, and `--calibration` accepts two normalized image points and a known distance in metres (Direct/Enhanced still images). Neither changes focal length. A single known distance does not establish accuracy of all reconstructed geometry.

## Traceability and data admission

`camera_context` in the depth/animation manifests and metric local views records the upright (rectified when applicable) and processed dimensions, original focal request and provenance, half-pixel grid transform, assumed native K, transformed K, and effective centered scalar K used by the model. The relative fy discrepancy records rounding-related anisotropy instead of falsely presenting the native camera as fully calibrated. Distortion mode and coefficients remain explicit. `splat_grid` separately records the actual generation grid for surface-native Direct GS; it does not pretend the processed RGB and depth were produced at native resolution. Older consumers may ignore this additive metadata; do not assume grid equivalence.

Depth cache signatures now include camera contract version, focal unit and active sensor width. Old depth caches are deliberately invalidated. Existing PLY outputs are unchanged.

Raw `--human-pointmap` imports now validate XYZ reprojection against the effective processed camera before extracting Z. The deterministic native-grid sample has a provisional median error limit of 0.5% and p95 of 2% of the image diagonal, with at least 128 valid foreground samples. Incompatible pointmaps are rejected rather than silently coerced. This does not certify metric scale, surface accuracy, or unsampled regions. Canonical model output may require an explicit model-specific adapter before it passes. A validated prepared guidance retains its reference K and is rejected if the camera changes. Existing `--human-guidance` files without XYZ verification are still accepted under their prior explicit alignment contract, but the report labels them `declared_aligned_unverified_xyz`.

## Tests and limits

Full CPU test suite: 369 passed, 7 skipped. No real GPU inference, no Windows or LichtFeld runtime test. Panel bindings were tested with the existing host double. Native SAPIENS inference, full intrinsics propagation through native predictors, arbitrary calibrated crops, more rigorous pointmap uncertainty / coverage validation, presets, robust multiresolution solver, and Enhanced photometric transactions are future work. No new dependency.
