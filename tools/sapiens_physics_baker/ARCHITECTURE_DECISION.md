# Human Asset Baker — canonical architecture

This document is the current architectural summary.

See:
- `docs/ADR-001-appearance-first-physics-optional-video.md`
- `docs/ADR-002-automatic-scale-resolution.md`
- `docs/ADR-003-observed-visual-structural-body.md`
- `docs/WINDOWS_BATCH_UI.md`

## Core principle

One person is represented by two related but independent models:

1. **Observed Visual** — maximizes fidelity to the source image/video.
2. **Structural Body** — explains the human body behind that observation for scale, rigging and Physics.

The Structural Body never replaces clearly observed visual geometry.

## Canonical graph

    SOURCE
      |
      +--> VISUAL GEOMETRY
      |      Sapiens Pointmap
      |          OR
      |      ml-sharp Gaussian Splats
      |
      +--> HUMAN OBSERVATIONS
             Sapiens Matte / Seg / Normal
             Pose on demand

      +--> Depth Pro 2 optional metric/depth expert

                    |
                    v
              SCALE / CAMERA
                    |
              SCALE LOCKED
                    |
          +---------+----------+
          |                    |
          v                    v
    VISUAL APPEARANCE     STRUCTURAL MHR
                              ^
                              |
                       SAM 3D Body
          |                    |
          +---------+----------+
                    |
           MHR CORRESPONDENCE
                    |
                    v
             PHYSICS optional

## Primary geometry choices

Normal UI:

    Geometry
    [ Sapiens | ml-sharp ]

    [ ] Depth Pro 2

Sapiens native output remains Pointmap/observed surface.

ml-sharp native output remains Gaussian Splats.

Depth Pro 2 is a reusable metric/depth expert for either mode.

## Source fidelity

No application-level crop is required.

All provider outputs map back to source coordinates.

Partial body, portrait and occlusion are valid inputs.

Visible geometry has priority over inferred anatomy.

## Scale

Scale is resolved before Physics.

If the user provides body height, it is authoritative.

For partial bodies, Pose and optionally SAM 3D Body/MHR may be invoked before Physics to estimate full-body stature and solve the global scale.

The same locked scale applies to both visual and structural representations.

Physics stores the Appearance and scale hashes and becomes stale when either changes.

## Appearance

Default renderer:
- Unlit / photo fidelity.

Keep render layers separate:
- source appearance;
- optional Albedo;
- Ngeom;
- Nsapiens;
- Nphys;
- Ndetail;
- optional material maps.

Albedo/Ndetail/PBR maps may be precomputed and cached but are not required for Unlit.

Changing render mode never reruns ML and never changes Physics.

## Full body

Structural completion and visual completion are separate:

    [ ] Complete body for Physics
    [ ] Complete unseen appearance for Rendering

MHR can infer hidden/out-of-frame body structure without inventing visible texture.

## Structural body

Preferred:
- Sapiens Pose when useful;
- SAM 3D Body for initialization;
- MHR for final structural representation.

MHR provides:
- complete body topology;
- skeleton;
- skinning;
- hidden/out-of-frame support.

## Correspondence

Generate a dense MHR correspondence between observed visual samples and fitted MHR.

Store:
- MHR triangle;
- barycentrics;
- body region;
- skin weights;
- bone influences;
- visibility;
- confidence.

This replaces the need for DensePose as a mandatory dependency.

## Physics

Physics consumes:
- scale-locked MHR;
- skeleton/skinning;
- observed-to-MHR correspondence;
- Nphys;
- optional observed shell/controllers.

Physics does not depend on:
- Albedo;
- source RGB;
- Ndetail;
- PBR textures.

Mechanical hierarchy remains:

    Skeleton
      -> Core
      -> Soft
      -> Surface controllers
      -> observed visual representation

The render mesh/GS is not the mass-carrying physics mesh.

## Video

Initial video support is Appearance-only.

Preferred HQ:
- Depth Pro 2 video;
- Sapiens Matte/Seg/Normal;
- optional Sapiens Pointmap;
- source appearance;
- temporal stabilization.

ml-sharp per-frame video remains experimental until temporal GS consistency is solved.

Do not imply persistent 4D topology from a frame sequence.

## Caching

Cache invalidation follows dependency domains:

Render-only changes:
- Albedo;
- Ndetail;
- Roughness;
- renderer choice;

do not invalidate Physics.

Structural changes:
- visual geometry affecting correspondence;
- scale;
- MHR fit;
- correspondence;

may invalidate Physics.

## Process architecture

Unchanged:
- lightweight ML-free orchestrator;
- separate provider environments;
- one heavyweight GPU model/process at a time by default;
- process exit as primary VRAM release;
- provider-major scheduling for batch;
- raw inference cache separated from derived fusion/pack stages.
