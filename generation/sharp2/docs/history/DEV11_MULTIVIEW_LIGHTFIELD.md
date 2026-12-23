# Sharp2 Dev11 — Few-view Multiview / LichtFeld core

Dev11 moves the active development path away from generator-specific workflows and onto a generator-agnostic few-view reconstruction core.

## Geometry policy

- **VGGT-Omega is the global camera/geometry initializer.** Its extrinsics remain OpenCV camera-from-world matrices and its scene scale remains relative.
- **RoMa-Omega is independent pair evidence.** Sharp2 plans only enough dense pairs to obtain a connected graph plus redundant constraint cycles instead of matching all O(N²) pairs.
- **COLMAP is an interchange format and optional BA backend, not the primary pose finder.** Sharp2 writes the VGGT poses into a COLMAP dataset. pycolmap is allowed to refine those poses only when the accepted RoMa graph is sufficiently constrained.
- **LichtFeld is the multiview Gaussian optimizer.** The COLMAP dataset contains the source images, cameras and an optional VGGT depth point-cloud seed (`points3D.ply`). LichtFeld currently prioritizes this PLY seed while retaining the COLMAP cameras.

## Few-view BA rule

Default policy:

- 2–3 views: BA disabled, even if all pairs validate.
- 4+ views: BA is considered only when the accepted dense graph is connected, contains at least one independent cycle, has sufficient dense inliers, and passes the minimum evidence score.
- Few-view BA keeps focal length and principal point fixed by default; focal refinement is explicit opt-in.
- A BA result is accepted only if its mean reprojection error remains finite and does not regress materially; otherwise Sharp2 keeps the original VGGT initialization.
- pycolmap is refinement-only. Sharp2 never launches incremental SfM from scratch in this path.
- Principal point refinement remains off by default. Pairwise RoMa tracks use a minimum track length of 2 because this is a few-view refinement problem.
- If pycolmap is missing or fails, the pipeline fails closed to the original VGGT poses rather than replacing them with an incomplete solution.

## New modules

- `multiview_pairing.py`: plans a matchable VGGT spanning tree plus minimal cycle edges for RoMa validation.
- `multiview_validate.py`: executes the pair plan against the persistent RoMa-Omega worker. Fast mode is tried first; borderline failures can retry precise.
- `multiview_graph.py`: builds the accepted constraint graph and decides whether BA is sufficiently constrained.
- `roma_tracks.py`: triangulates validated dense pair samples into conservative two-view COLMAP tracks.
- `colmap_multiview.py`: exports source images, native intrinsics, VGGT poses, RoMa tracks and a confidence-filtered VGGT seed cloud to a standard COLMAP/LichtFeld dataset.
- `pycolmap_refine.py`: optional bundle-adjustment refinement only.
- `multiview_pipeline.py`: small orchestration CLI for plan/export and automatic fail-closed BA.
- `lichtfeld_lightfield.py`: native LichtFeld off-axis quilt renderer using parallel cameras and principal-point shift; no toe-in.

## Typical runtime

1. Run VGGT-Omega once on all selected views, producing `vggt_geometry.npz` and `vggt_cameras.json`.
2. Plan the minimum dense pair set:

   `python multiview_pipeline.py plan vggt_geometry.npz vggt_cameras.json pair_plan.json`

3. With the RoMa worker running, validate the planned pairs:

   `python multiview_validate.py pair_plan.json roma_edges`

   This writes `roma_edges/multiview_edges.json`.

4. Export the LichtFeld dataset:

   `python multiview_pipeline.py export vggt_geometry.npz vggt_cameras.json roma_edges/multiview_edges.json dataset --ba auto`

5. Load `dataset` as a COLMAP dataset in LichtFeld. `dataset/sparse/0/points3D.ply` is the VGGT seed. If auto BA succeeded, refined binary COLMAP cameras are copied next to the text initialization and take precedence on import.

## VGGT seed cloud

`colmap_multiview.py` reconstructs world points directly from VGGT depth + intrinsics + camera-from-world extrinsics using the same OpenCV convention as upstream VGGT. RGB is sampled in the exact center-crop / bicubic resize / white-pad frame used by VGGT-Omega. Padded pixels are excluded. Confidence is filtered per view and then spatially sampled; a final confidence-first voxel dedupe bounds the seed size.

The seed is **relative-scale geometry**. It is intended to improve LichtFeld initialization in the few-view regime; it does not claim metric scale. Existing DP2/RoMa scale calibration remains a separate path where metric output is required.

## COLMAP export details

Each source image receives a PINHOLE camera so `fx`, `fy`, `cx`, and `cy` remapped from the VGGT preprocessed frame are preserved individually. VGGT world-to-camera `R,t` are written directly to `images.txt` using COLMAP quaternion order `qw qx qy qz`.

When BA is not recommended, `images.txt` contains no 2D tracks and LichtFeld can still train from cameras + source images + `points3D.ply`. When BA is recommended, validated RoMa samples are triangulated with the VGGT cameras and written to `points3D.txt` with proper two-view tracks.

## Light-field rendering

LichtFeld's current Python API exposes `render_lightfield_view_u8()`. Dev11 uses the documented off-axis geometry:

- all views share one camera rotation;
- the eye is translated along camera-local X;
- the target is translated by the same amount, so cameras stay parallel;
- `shift_x = fy * baseline_offset / focus_distance` keeps the focus plane aligned;
- no toe-in rotations are introduced.

The helper creates quilts only after a Gaussian scene has been trained/loaded. It is a renderer, not a reconstruction or fusion stage.

## Validation status

Dev11 CPU tests cover graph policy, pair planning, triangulation, COLMAP text export, VGGT seed generation, camera-to-world export and light-field math. GPU execution of VGGT-Omega/RoMa-Omega, pycolmap BA and native LichtFeld training/rendering remain machine-level release gates.


## Metric scene scale reuse

Direct pairwise metric pose recovery may use one validated DP2+RoMa pair. Reusing a common VGGT metric scale for a non-overlapping view is stricter: Sharp2 requires at least **two independent accepted front-overlap calibrators** by default, then applies robust median/MAD filtering and an independent DP2-vs-scaled-VGGT depth check on the candidate. A synthetic rear anchor never calibrates metric scale.
