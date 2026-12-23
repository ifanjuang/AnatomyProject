# Sharp2 7G.1D.9D — Optional shared-identity qualification

Base: 2f66157 (7G.1D.9C). Additive, read-only diagnostic. No default-path or PLY changes.

## Operating modes

- Monocular (default): unchanged. No dependency on additional images, UV atlas fusion or shared identity.
- Optional multi-photo texture only: keep primary shape and pose; use qualified UV1/UV2 correspondences to add source colors (9C).
- Optional multi-photo morphology only: evaluate independent SAM3DB shape/scale hypotheses, retain primary unless a later evidence-based fit qualifies another candidate (9D).
- Optional both: jointly qualified geometry and textures, still preserving UV0 independently. Different appearances may contribute shape evidence but must not be merged into one appearance atlas without region-specific admission. A caller-declared shape session indicates compatible age/body state, not identity verification.
- Held-out views: must not determine candidate selection or tune thresholds. They are reported separately and later need independent image/geometry evidence; agreement with a held-out *model prediction* is not independent geometric truth.

## Upstream audit before development

- Meta SAM3DB pinned source `b5c765a0d89d789985e186d396315e7590887b94`, `sam_3d_body/models/heads/mhr_head.py`, blob `013fca9b94665f65d3d3a7a754aac30c4d695933`: https://github.com/facebookresearch/sam-3d-body/blob/b5c765a0d89d789985e186d396315e7590887b94/sam_3d_body/models/heads/mhr_head.py . Native identity vector 45, scale coefficients 28, linear scale expansion to 68; raw model parameters concatenate 136 pose entries and 68 expanded scale entries. Native vertices in centimeters are divided by 100 and Y/Z flipped before adding camera translation (see our existing export). The pinned forward multiplies predicted facial expression coefficients by zero (and zeros jaw pose); do not use these as measured facial expressions. A nonzero expression in an export is not proof of accurate expression either. SAM3DB and Sapiens2 run independently for each input; no claimed native multi-photo solver.
- Official Meta MHR conversion tool: https://github.com/facebookresearch/MHR/blob/main/tools/mhr_smpl_conversion/pytorch_fitting.py . Inspected blob `5728c2ce89790f544b1d6441fa468f6c37562281` (current main at review). `PyTorchMHRFitting.fit(target_vertices, single_identity=True, is_tracking=False, ...)` already separates shared identity/scales and per-frame parameters; uses dense corresponding MHR meshes. Reuse/benchmark before implementing another nonlinear solver. It fits model hypotheses, not actual observed surfaces, unless explicitly adapted for reliable partial evidence. Check exact compatible version and license before executing. The SMPL fitter also has a shared identity refinement path. No code copied and upstream fitter not yet executed.
- Probabilistic multi-image body shape estimation: https://openaccess.thecvf.com/content/CVPR2021/html/Sengupta_Probabilistic_3D_Human_Shape_and_Pose_Estimation_From_Multiple_Unconstrained_CVPR_2021_paper.html . Relevant principle: share identity across varying pose/camera; uncertainty-aware evidence aggregation. Our parameter-distance diagnostic is not that probabilistic method. FRESA and GIGA remain comparison candidates (9C notes).
- UE 5.9 Preview notes https://dev.epicgames.com/documentation/unreal-engine/unreal-engine-5-9-preview-release-notes and official Preview 2 announcement https://forums.unrealengine.com/t/preview-2-unreal-engine-5-9-preview/2852840 ; morph target and skin-cache docs https://dev.epicgames.com/documentation/unreal-engine/morph-target-previewer and https://dev.epicgames.com/documentation/en-us/unreal-engine/skeletal-mesh-rendering-paths-in-unreal-engine . UE supports GPU skeletal mesh morph evaluation; this does not automatically deform the custom Gaussian renderer. Keep existing PackedToSource mapping, fixed skeleton during physics, and separate pose variants. No UE build or renderer changes.

## Implemented contract

`shared_identity.py` reads 2–32 explicitly supplied raw `sharp2.mhr_evidence/1` exports, their exact inference image and mask files. The inputs may have different cameras/poses but must share the same source revision, checkpoint/config/MHR hashes, inference mode, ordered mesh topology. Reject duplicate image hashes, invalid coefficients or foreign checkpoints; reject existing output. Identity/appearance is declared, not recognized. It does not change sources. Inputs are hashed again before publication of diagnostic JSON.

Select a robust representative (named `medoid` in report): median distance to the other fitting views, from the Euclidean combination of the separate RMS shape and scale coefficient distances. No averaging of parameter vectors. Select the actual paired identity/expanded native scale tail from one input, not a combination of incompatible blocks. Primary wins exact score ties. The coefficient distance is not calibrated, is not anatomical error, and does not guarantee improvement. Two observations cannot determine which is more accurate from coefficient agreement alone. A majority of biased views can defeat this diagnostic. Hold-outs never affect selection. No automatic application to any master asset.

Optional `--mhr-model` uses the exact trusted local TorchScript checkpoint, verified by digest. Replay each original vector in its original pose/expression and camera frame; all must pass the native-coordinate gate (max absolute vertex distance 1e-4 in exported model units) before comparing shared candidate hypotheses. For candidate evaluation, preserve each view's native 136 pose parameters, expression and camera translation, replace only the 45 identity values and 68 scale tail with the selected source's paired values. This is a fixed-pose forward comparison against model-predicted vertices, NOT joint fitting, recalibration, metric accuracy or independent validation. Full inference may contain adjustments not replayable with the raw exported fields: fail closed. No candidate meshes are published. Trusted local model only; TorchScript is the existing upstream interface (deprecated in PyTorch, not a new long-term dependency).

Example (paths illustrative; use exact inference image/mask from each SAM3DB run):

```powershell
& $worker .\shared_identity.py --subject-id SubjectA --shape-session session-A `
  --primary front `
  --view front Q:\Outputs\SubjectA\mhr_front.npz Q:\Outputs\SubjectA\front_inference.png Q:\Outputs\SubjectA\front_mask.png `
  --view profile Q:\Outputs\SubjectA\mhr_profile.npz Q:\Outputs\SubjectA\profile_inference.png Q:\Outputs\SubjectA\profile_mask.png `
  --output Q:\Outputs\SubjectA\identity_diagnostic.json
```

Optional: append `--mhr-model Q:\Models\sam-3d-body-dinov3\assets\mhr_model.pt` for exact replay. Optional additional view with `--holdout ID` requires at least two other fitting images. Run this only when explicitly choosing multi-photo; the normal single-image pipeline is unchanged.

## Next steps / acceptance gates

1. On actual SubjectA/SubjectB exports, qualify exact model replay, source pose and scale conventions. Do not mix different people, model revisions or appearance states. For same pose with calibrated overlapping views, use existing multiview camera/reconstruction pipeline rather than articulated registration.
2. Benchmark Meta's official single-identity fit on admitted MHR model hypotheses. Compare primary, robust representative and official shared fit; no geometry publication at this stage. Then fit with visibility-aware Sapiens2/DP2 pointmap, normal, mask and keypoint evidence, not hidden predicted vertices as ground truth. Refit camera and per-view pose without altering reference photo colors. Allow per-region admission and conservative rollback to original single-image result. Reserve held-out independent photos for evaluation.
3. Pose canonicalization: canonical face anchors, local deformation gradients, reject singular/folded or ambiguous surfaces; normal inverse-transpose and covariance transport, maintain garment/hair separation. Use facial expression-capable FLAME/other qualified estimator, not zero SAM3DB expression coefficients. Test synthetic articulation and genuinely different real poses.
4. UV1 and UV2: directly project best original UV0 observations into adaptive UDIM tiles; assess resolution, sharpness, angle and alignment; do not average high-frequency detail. Preserve source/estimated/generic provenance and primary view; use separate material/albedo path for differing illumination. Retain the single-photo and texture-only options.
5. GPU baking and atlas integration: nvdiffrast parity, chart padding, confidence-aware mipmaps and UE native/custom shader qualification. Background SHARP immutable. Morph and physics transport only once anatomical binding is qualified.

Tests: synthetic coefficient outlier, two-view tie, held-out exclusion, source hashes and topology, source replay failure, per-pose and per-expression preservation, CPU synthetic TorchScript load and end-to-end fixed-pose replay, plus prior UV/MHR/export regressions. Real MHR checkpoint and real photos not available here. No trained-model inference or GPU/UE validation.
