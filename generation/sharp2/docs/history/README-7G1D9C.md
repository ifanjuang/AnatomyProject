# Sharp2 7G.1D.9C — Multi-photo canonical observation accumulator

Base: 7G.1D.9B (fbe29dc). Additive diagnostic; no PLY/SHARP/UE modification.
Date: 2026-12-09.

## Why before real MHR fitting?

A canonical texture must support multiple observations without assuming a fixed
pose, camera, lighting or a common source image grid. First qualify the atlas
accumulator given explicit, independently admitted posed meshes; then integrate
real registration and re-run the same tests. This is not a new HMR model.

## Reviewed references

- GIGA (3DV 2026): https://github.com/antonzub99/giga and https://vcai.mpi-inf.mpg.de/projects/GIGA/ . Inspected `scripts/generate_static_textures.py` (blob ea7948fc80da81beccc6f440469f0e8c6c2cab15): constructs seam-aware mesh from SMPL-X, calls `collect_uv_texture` with nvdiffrast and `best`/`softmax` top-k strategies, writes approximate RGB JPEG. Dataset path uses supplied motion/pose and cameras; no arbitrary independently posed images fitting is implied. Its separate projector source was not retrieved. Use as GPU baseline; retain raw observation provenance instead of JPEG/softmax as our master. License/dependencies/checkpoints still need qualification.
- FRESA (CVPR 2025): https://rongakowang.github.io/fresa/fresa.html and https://github.com/rongakowang/FRESA . Few-image canonicalization with predicted personalized shape/skinning and pose-dependent deformations. Candidate reference, not integrated.
- UP2You (ICLR 2026): https://github.com/zcai0612/UP2You and https://arxiv.org/abs/2509.24817 . Unconstrained photos -> synthesized orthogonal views -> reconstruction. Keep generated views as hypotheses, not direct observations. README specifies Python 3.10, torch 2.4.1/CUDA 11.8 and Linux PyTorch3D package, so use isolated worker if tested, never downgrade Sharp2.
- OpenMVS https://github.com/cdcseacave/openMVS/blob/develop/docs/pipelines.md : view selection and seam leveling; applicable after known geometry/pose and visibility. Compare with mvs-texturing; neither solves articulated human alignment directly.
- Sapiens2: https://github.com/facebookresearch/sapiens2 ; pointmaps, normals, segmentation, matting, pose. SAM 3D Body: https://github.com/facebookresearch/sam-3d-body ; single-image MHR fitting, not an advertised jointly fitted multi-photo identity. Use independent per-image evidence then fit one shared shape with per-view nuisance variables.
- UE 5.9 Preview: https://dev.epicgames.com/documentation/unreal-engine/unreal-engine-5-9-preview-release-notes and https://dev.epicgames.com/documentation/unreal-engine/streaming-virtual-texturing-in-unreal-engine ; UDIM top-left import convention, per-tile resolutions. https://dev.epicgames.com/documentation/en-us/unreal-engine/morph-target-previewer ; native morph targets require skeletal mesh topology, not automatic Gaussian support. Do not claim custom shader VT or morph integration.

## Current contract

Each `observed_uv_bake.py` input already contains its own posed camera-space mesh,
calibrated source image and depth/subject mask. Supply separate UV0 exports,
then bake the **same ordered canonical triangle/corner UV chart** at the same
UDIM tile/size for each view. Never infer identity by vertex count. Use existing
`canonical_topology.match` to validate/reorder the *inputs*, then rebake. Cross-
model correspondences must be supplied, not guessed.

Explicit caller declarations `--subject-id` and `--appearance-id` mean the
photos depict the same individual in a compatible appearance state. This is
not automatic identity/garment verification. Different clothes, hairstyles,
makeup, age or large morphology changes require separate appearance/shape
sessions or region-level masks (future). Do not merge arbitrary old photos.

```powershell
& $worker .\multiview_uv.py --subject-id SubjectA --appearance-id session-A `
  --primary front --view front Q:\Outputs\SubjectA\BakeFront Q:\Outputs\SubjectA\mesh_front.npz `
  --view profile Q:\Outputs\SubjectA\BakeProfile Q:\Outputs\SubjectA\mesh_profile.npz `
  --output Q:\Outputs\SubjectA\MultiUV1001
```

This is a usage example; these paths and real posed meshes have not been
verified. `--view` takes ID, bake directory and exact mesh NPZ. Source report,
RGB/support and mesh SHA-256 are verified, chart digest and tile must match,
exact duplicate photo hashes rejected, source ownership maps must agree. Each
texel chooses an actual baked RGB sample (no averaging/color correction).
Primary wins on its admitted texels unless canonical ambiguity is flagged;
other texels choose the largest incidence cosine with stable ties. An sRGB
channel spread >24 bytes (configurable) is flagged, not treated as calibrated
color difference; disagreement outside primary support remains unresolved.
Ambiguous texels from any view fail closed, including primary overlap. Original
UV0 remains immutable. No genuine new evidence is asserted by agreement of two
estimates. Save `source_view`, `source_px`, `observation_count`, `color_spread`,
`conflict`, `incidence`, `face`, `provenance`. Status 0 outside, 1 observed
resampling, 2 unknown, 3 ambiguous. Source index -1 means no accepted sample.
Up to 32 views and 4,194,304 texels/tile; in-memory CPU diagnostic, not yet tiled
streaming. No shading normalization, color blending, confidence calibration,
registration, normals merge or actual pose/morph fitting in this version.

## Roadmap — maximum fidelity, multiple source photographs

1. Session manifest: image hash, EXIF orientation/crop/intrinsics, distortion,
   declared identity, appearance state, time, pose/expression and held-out role.
   Same-pose multiview with calibration -> geometric reconstruction; differing
   poses -> per-image model evidence, never rigidly align the entire subject.
2. Shared MHR identity: estimate each camera/pose/expression from SAM 3D Body;
   align Sapiens2 pointmaps/normal evidence and DP2 metric hypotheses separately.
   Joint robust fit of shared skeleton/body shape and individual canonical
   surface offsets with per-photo camera/pose/expression. Robust visible
   point-to-plane, keypoint, silhouette and normal losses; confidence by region;
   never fit hidden regions as measurements. Scale uncertainty and known
   dimensions explicitly tracked. Separate garments/hair and pose-dependent
   offsets. Compare single-view and joint fits on independent held-out photos.
3. Canonicalization: same control-point identity, barycentric face binding,
   pose-specific offsets, local deformation Jacobians; reject foldovers and
   near-singular transforms. Transform normals with inverse-transpose in forward
   deformation (transpose for inverse normal transport), normalize, orient
   consistently and store tangent residuals. Do not average posed meshes or
   camera-space normals. Estimate anatomical morphs only from repeated evidence;
   expressions and soft-tissue deformation do not change shared identity.
4. UV1 accumulation (CPU baseline now implemented). Add local native pixel
   footprint, sharpness, saturation, segmentation/visibility confidence and
   anatomical residual tests. Compare primary-preserve vs best-view and
   graph-based region selection. Exposure/white balance correction in derived
   atlas only, anchored to common surface regions and material class, no
   alteration to UV0; seams and conflict diagnostics. Separate RGB baked
   lighting from inferred albedo; no averaging fine photographic detail.
5. UV2 adaptive UDIM: sample directly from original per-view UV0 through
   composed correspondence, avoid UV0->UV1->UV2 repeated resampling. Track native
   sampling density and observed/inferred/generic provenance per texel;
   selective 2K/4K/8K, chart padding and normal-aware mipmaps. New real photo
   may replace generated/generic regions but never silently overwrite qualified
   source evidence. GPU parity nvdiffrast then out-of-core tiles.
6. Generative completion only after all qualified real views: use UP2You,
   SMPLitex/DiGS, generic UV maps with region-adaptive color and material
   correction; label inferred values and confidence; do not overwrite real
   observations. Same-person close-ups can fill UV2 directly if correspondence
   is sufficiently precise.
7. Shared master shape and pose variants: one geometry/atlas identity plus
   separately stored pose/expression and deformation residuals. Store canonical
   attachment, rest frame, weights/morph deltas and uncertainty. In UE5
   evaluate morph+skin/deformation, transport covariance C'=F C F^T and
   normal inverse-transpose; UVs follow the rest surface. Separate original
   photograph scene from freely posed person; SHARP's background stays unchanged.
   Test stereo, occlusion, exact UV projection and renderer permutation before
   runtime activation. No live Unreal modification in this step.
8. Tests: synthetic known pose/geometry, UV seams/overlaps, rotation, scale,
   false matches, complementary coverage, color conflict, independent real
   views, holdout render/geometry error and temporal/stereo stability.

All external methods are candidates, not benchmarks executed in this session.
No external source code copied. No CUDA, UE5 build or real photo validation.
