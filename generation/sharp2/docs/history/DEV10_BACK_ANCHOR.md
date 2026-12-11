# Sharp2 Dev10.4 — Back Anchor Control + Dual-Anchor 360

Dev10.4 adds an explicit rear-view control path for generated 360 completion. The core rule is unchanged: generated imagery never becomes ground truth simply because it exists.

## Why this exists

A single front image + Orbit generation tends to fail exactly where a 360 completion is weakest: rear head orientation, hair placement, hand/arm occlusion and screen-locked lighting. Direct RoMa validation from a front photograph to a rear photograph is also structurally wrong because the two views may have almost no common visible surface.

Dev10.4 therefore introduces two separate ideas:

1. **Back Anchor Control** — generate and independently validate one controlled 180-degree rear view.
2. **Dual-anchor validation** — use the real front image for the front hemisphere and the approved Back Anchor for the rear hemisphere, while VGGT-Omega provides one common relative camera frame for all views.

## Back Anchor preparation

`back_anchor_control.py` consumes:

- the real source image;
- an authoritative subject mask.

It writes:

- `source_subject_rgba.png` — upright real RGB + authoritative alpha; this is the primary Comfy input in `back_anchor_generate.py`;
- `silhouette_strict.png` — mirrored full outer contour;
- `silhouette_body.png` — simplified mirrored body envelope, preferred for hands/hair/asymmetric clothing;
- `head_hair_control.png` — local top-of-subject structural control;
- `back_anchor_prompt.txt` — compact camera-only / 3D-occlusion / world-light prompt;
- `back-anchor-control.json` — roles, policies, recommended strengths and coarse lighting cue.

The body silhouette is processed on a <=1024 px proxy for speed, then returned to native size. The strict contour remains available separately.

Example:

```powershell
python back_anchor_control.py `
  "Q:\scene\source.png" `
  "Q:\scene\subject.png" `
  "Q:\scene\back-controls" `
  --silhouette-mode body
```

## ComfyUI integration

The Generator Bridge now supports multiple named image uploads:

```powershell
python generator_bridge.py `
  --workflow "Q:\workflows\back_anchor_api.json" `
  --bindings "Q:\workflows\back_anchor_bindings.json" `
  --input-image "Q:\scene\back-controls\source_subject_rgba.png" `
  --image-bind "silhouette_image=Q:\scene\back-controls\silhouette_body.png" `
  --image-bind "head_control_image=Q:\scene\back-controls\head_hair_control.png" `
  --set "prompt=..." `
  --output "Q:\scene\back-generation"
```

Uploads use deterministic role + content-hash filenames so references with identical local basenames cannot overwrite each other inside ComfyUI.

Sharp2 still does **not** embed MiniMax/H3 node IDs. The workflow must be exported in ComfyUI API format and mapped through a bindings JSON.

## One-command Back Anchor run

`back_anchor_generate.py` performs:

1. control preparation;
2. Comfy generation;
3. generated-image selection;
4. SAM subject-mask selection against the expected silhouette;
5. Back Anchor validation;
6. `back-anchor-report.json` publication.

Example:

```powershell
python back_anchor_generate.py `
  "Q:\scene\source.png" `
  "Q:\scene\subject.png" `
  "Q:\scene\back-anchor" `
  --workflow "Q:\workflows\back_anchor_api.json" `
  --bindings "Q:\workflows\back_anchor_bindings.json" `
  --output-node 142 `
  --cache "Q:\GS_Tools\Sharp2\cache\generation" `
  --cache-fingerprint "H3-BackAnchor:<model-and-workflow-revision>"
```

If the base Sharp2 Python environment does not contain transformers/SAM, use `--sam-python` to point to the existing semantic worker environment. No dependency is installed automatically.

## Back Anchor validation

`back_anchor_validate.py` checks only properties it can support from masks/images:

- rear silhouette IoU;
- subject centroid drift;
- subject height/width drift;
- head/hair/shoulder envelope IoU;
- head/hair horizontal placement;
- a diagnostic for obvious screen-locked lateral lighting when the real source contains a sufficiently strong lateral cue. Because albedo/clothing can create the same signal, this is a warning by default and becomes a hard gate only with `--strict-lighting`.

It deliberately does **not** claim that a binary mask can prove identity or subtle head yaw. This is recorded in the validation report.

A Back Anchor is only usable when:

- `back-anchor-report.json -> approved = true`;
- its validation report is accepted;
- the referenced image and subject mask still exist.

## VGGT rear-sector gate

Even an image that passes the visual Back Anchor checks is not automatically treated as a geometric 180-degree view.

When `synthetic_completion.py --back-anchor-report ...` is used, the Back Anchor is included in the same VGGT-Omega inference as the real image and Orbit candidates. It is promoted to the second reference only if:

- VGGT rotation is within the configured rear sector (default 145°–180°);
- VGGT valid-depth fraction passes the normal confidence threshold.

If this gate fails, Sharp2 silently returns to the conservative front-only policy. It does not use a visually convincing but geometrically non-rear image as a second anchor.

## Dual-anchor 360 validation

With an approved + VGGT-valid Back Anchor:

- front candidates are matched with RoMa-Omega against the **real image**;
- rear candidates are matched with RoMa-Omega against the **Back Anchor**;
- around the front/rear transition, one fallback reference may be tried;
- the selection budget reserves a front overlap view for metric calibration and, when available, a rear candidate.

This fixes the Dev10.3 structural limitation where all candidates were required to match the real front photo.

## Metric placement of rear views

A synthetic Back Anchor is not used to invent metric scale.

Metric scale is calibrated only from front candidates that have:

- real-front RoMa correspondences;
- DP2 metric depth;
- an accepted Dev10.3 pose-scale solution.

Those accepted translation scales are robustly combined into one common `meters_per_vggt_unit` value. Because all views in one VGGT inference share one relative scene frame, that common scale can be applied to rear VGGT poses.

Before a rear pose is accepted, scaled VGGT depth must independently agree with that candidate's own DP2 depth inside the propagated subject mask. If no front metric calibration exists, all rear candidates are rejected.

The resulting rear pose report explicitly states that no direct front/rear 2D correspondences are claimed.

## Fusion

The existing transactional fusion rules remain:

- real/base PLY is immutable;
- subject + clip + depth + footprint + local confidence gates remain active;
- contradictions against the real anchor are rejected;
- locally supported additions enter `master.ply`;
- unsupported novel geometry remains in `hypothesis.ply`;
- provenance stays in sidecars.

For rear candidates the global fusion confidence uses:

- RoMa rear-reference consistency;
- calibrated VGGT global-pose support;
- candidate DP2/VGGT depth agreement.

## 360 command

```powershell
python synthetic_completion.py `
  "Q:\scene\anchor_Sharp2\<job>" `
  "Q:\scene\subject.png" `
  "Q:\scene\completion-360" `
  --video "Q:\scene\orbit.mp4" `
  --back-anchor-report "Q:\scene\back-anchor\back-anchor-report.json" `
  --cache "Q:\GS_Tools\Sharp2\cache" `
  --view-limit 4
```

Important defaults in dual-anchor mode:

- Back Anchor VGGT sector: 145°–180°;
- front/rear RoMa switch: 105°;
- transition fallback window: ±18°;
- metric-scale calibration view: <=70° from the real anchor;
- final synthetic views: maximum 4.

## Validation status

Dev10.4 CPU/unit validation covers control preparation, prompt policy, lighting screen-lock detection, multi-image Comfy binding, cache invalidation from control-image content, dual-anchor selection, global VGGT metric-scale calibration, rear DP2/VGGT depth validation and fusion confidence handling. The cumulative regression currently passes **165/165 CPU tests**.

Still requiring the target machine:

- actual MiniMax H3 Back Anchor workflow and node bindings;
- SAM model execution in the user's worker environment;
- VGGT-Omega inference on RTX 4090;
- RoMa-Omega inference on RTX 4090;
- real 360 sequence quality and camera continuity;
- final PLY visual inspection in LichtFeld.

Do not label a generated 360 as geometrically validated until those GPU/runtime checks pass on a real scene.
