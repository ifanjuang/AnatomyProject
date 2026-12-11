# Dev12.5
- Subpixel depth interpolation rejects discontinuities and invalid samples; tolerance increases with bounded local depth variation.
- Optional automatic candidate manifest from accepted metric pose graph and extended splat manifest. The input must declare `frame: metric_camera_z_m`; each indexed view must supply `ply`, `depth` (NPY camera Z metres), `intrinsics`, optionally `image` (already rectified and same dimensions as depth). Paths relative to source manifest. No automatic inference of calibration or metric units.
- Candidate COLMAP text cameras and images use inverse camera-to-world poses; points3D is empty because no triangulated tracks are supplied. Gaussian PLY is separate. Not a verified native LichtFeld import.
- Automatic candidate failures preserve baseline; explicit candidate failures remain errors. No automatic promotion.
- Remaining: upstream artifact producer, local confidence and order-independent selection, independent rendering validation, REFINE and UI integration, GPU tests.
