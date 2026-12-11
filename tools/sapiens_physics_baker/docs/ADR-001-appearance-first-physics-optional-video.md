# ADR-001 — Observation first, optional Physics, batch and video

Status: Accepted  
Date: 2026-11-30  
Branch: dev/sapiens-physics-baker

## Context

The baker must preserve the visual reconstruction produced from the source image while allowing a separate structural human model to be inferred for scale and Physics.

The visible reconstruction and the structural body are not the same object:

- the **Observed Visual** representation must remain faithful to the image;
- the **Structural Body** may infer hidden or out-of-frame anatomy;
- Physics is optional and must never be required to obtain a valid visual asset.

The product must also support:
- still images;
- image/folder batches;
- video Appearance without Physics;
- Unlit photo-fidelity rendering;
- optional relight/PBR rendering;
- optional full-body structural completion.

## Decision

The canonical pipeline is:

    SOURCE
      |
      +--> OBSERVED VISUAL GEOMETRY
      |      - Sapiens Pointmap
      |        OR
      |      - ml-sharp Gaussian Splats
      |
      +--> HUMAN OBSERVATIONS
             - Sapiens Matting
             - Sapiens Segmentation
             - Sapiens Normal
             - Sapiens Pose only when needed

      +--> optional Depth Pro 2 metric/depth expert

                    |
                    v
              SCALE / CAMERA
                    |
              SCALE LOCKED
                    |
          +---------+----------+
          |                    |
          v                    v
    VISUAL APPEARANCE     STRUCTURAL BODY
    source-faithful       SAM 3D Body -> MHR
          |                    |
          +---------+----------+
                    |
          MHR CORRESPONDENCE
                    |
                    v
              PHYSICS optional

## Geometry engines

The normal UI exposes exactly two primary visual geometry engines:

    Geometry
    [ Sapiens | ml-sharp ]

Depth Pro 2 is an independent optional enhancement:

    [ ] Depth Pro 2

Therefore the four meaningful combinations are:
- Sapiens;
- Sapiens + Depth Pro 2;
- ml-sharp;
- ml-sharp + Depth Pro 2.

### Sapiens mode

Native representation:
- Pointmap XYZ raster;
- source-image UV;
- triangulated observed surface when needed.

Human observations may also use:
- Matting;
- Segmentation;
- Normal;
- Pose on demand.

### ml-sharp mode

Native representation:
- Gaussian Splats;
- original SH/color appearance.

Do not force ml-sharp into a permanent mesh representation. Generate a canonical observed surface/depth representation only when scale, correspondence or Physics requires it.

### Depth Pro 2

Depth Pro 2 is not a third primary geometry engine. It is a metric/depth expert used for:
- metric depth;
- camera/focal information;
- macro-geometry validation/refinement;
- scale validation;
- video temporal depth.

Its output must not silently overwrite the primary visual representation.

## No application-level crop

The baker does not crop the person before reconstruction.

The source image/frame remains the reference coordinate space.

Providers may internally resize/pad according to their official preprocessing, but every output must retain enough metadata to map back to source coordinates.

The system must work with:
- full body;
- partial body;
- portrait/bust;
- occluded body;
- out-of-frame limbs.

## Stage A — Visual Appearance

Stage A is a first-class product and must be usable without Physics.

It contains or references:

### Geometry
- native visual geometry;
- optional canonical observed surface;
- source UV / camera mapping;
- metric scale provenance;
- geometry confidence.

### Appearance
- original source appearance for Unlit;
- optional Albedo for relighting/PBR;
- observed/inferred appearance masks;
- appearance confidence.

### Normals
Keep separate:
- `Ngeom`: derived from geometry;
- `Nsapiens`: raw Sapiens normal observation when available;
- `Nphys`: stable macro normal for contact/physics;
- `Ndetail`: render-detail normal.

Never replace one permanently with another.

### Semantics
- matte/alpha;
- body-part segmentation;
- confidence/entropy;
- observed/inferred/out-of-frame state where available.

## Rendering modes

### Photo / Unlit — default

This is the visual ground-truth mode.

For Sapiens:
- Pointmap/mesh geometry;
- source RGB via source UV;
- no relighting required.

For ml-sharp:
- native Gaussian appearance;
- no PBR conversion required.

Albedo is not used by default in Unlit.

### Relight / PBR — optional

May use precomputed:
- Albedo;
- Ndetail;
- Roughness;
- Specular/F0;
- SSS;
- Thickness;
- AO.

These maps are alternate render layers. They do not overwrite source appearance.

Switching render mode in UE must never trigger ML inference.

## Albedo and unseen regions

Albedo estimation applies to observed pixels/surface.

Structural completion of an unseen body region does not reveal the true unseen texture.

Therefore distinguish:

    [x] Complete body for Physics
    [ ] Complete unseen appearance for Rendering

The first is structural.
The second is a separate visual-completion problem.

Marigold Albedo must never be presented as ground-truth appearance for unseen body regions.

## Stage B — Structural Body and Physics

Physics is optional.

Structural fitting may be invoked earlier for scale if a partial body requires it, but it remains logically separate from the observed visual asset.

Recommended structural path:

    Sapiens Pose if needed
      -> SAM 3D Body
      -> MHR
      -> MHR correspondence raster
      -> Physics proxy

MHR is the structural representation:
- complete or partial inferred body;
- skeleton;
- skinning;
- body topology;
- hidden/out-of-frame completion.

The MHR body must not replace or reshape clearly observed visual geometry.

## MHR correspondence

The preferred dense body correspondence is generated from the fitted MHR itself.

For each visible source location / observed surface sample, record where possible:
- projected MHR triangle;
- barycentric coordinates;
- body region;
- MHR skin weights;
- structural bone influences;
- confidence;
- visibility/occlusion state.

This provides a direct bridge:

    observed visual surface
       <-> fitted MHR
       <-> skeleton / skin weights
       <-> Physics

External DensePose may remain an optional validation provider, not a core dependency.

## Partial-body rule

A partial source image is valid.

Example:

    head      OBSERVED
    torso     OBSERVED
    pelvis    INFERRED
    legs      INFERRED
    feet      INFERRED

The visual renderer uses observed geometry where available.

MHR may infer the missing body for:
- scale solving;
- skeleton completion;
- Physics.

The inferred body does not automatically become visible.

Physics may later expose two extents:

    Observed + structural support
    Full inferred body

This prevents invisible inferred limbs from creating unwanted collisions in portrait/bust use cases.

## Asset split

Visual asset:

    <name>.sapp

Physics asset:

    <name>.sphys

Physics references:
- exact Appearance SHA256;
- exact scale/provenance hash.

If geometry or scale changes, Physics becomes stale.

Render textures/maps may be external files referenced and hashed by the .sapp manifest rather than embedded into one large binary.

## Batch scheduling

Heavy providers are scheduled provider-major when possible.

Example:

    load Sapiens Seg once
      -> all pending images
      -> unload

    load Sapiens Matting once
      -> all pending images
      -> unload

    load selected geometry provider
      -> all compatible pending inputs
      -> unload

    optional Depth Pro 2
      -> all compatible pending inputs
      -> unload

    optional Marigold modality
      -> all pending inputs
      -> unload

Per-asset fusion/packing remains cache-aware.

## Video

Video is Appearance-only initially.

Recommended HQ video path:

    source video
      -> Depth Pro 2 video depth
      -> Sapiens matte/seg/normal
      -> optional Sapiens Pointmap
      -> temporal stabilization
      -> per-frame Appearance sequence

Important:
- Sapiens dense heads remain frame-based;
- Marigold inference remains frame-based;
- Depth Pro 2 provides the preferred temporally coherent metric depth;
- ml-sharp-per-frame is experimental until temporal GS consistency is solved;
- no persistent 4D topology is implied by simple per-frame reconstruction.

## Consequences

Positive:
- photo fidelity remains the primary visual truth;
- partial-body images are valid;
- Physics can use a complete inferred body without replacing visible geometry;
- scale can be solved before Physics;
- Unlit/PBR are runtime choices, not separate bakes;
- Sapiens and ml-sharp can coexist behind one architecture;
- Depth Pro 2 is reusable with either primary geometry provider.

Costs:
- the code must distinguish native visual geometry from structural MHR;
- correspondence becomes a first-class data product;
- Physics invalidation must include scale and Appearance hashes;
- video needs its own temporal processing layer;
- visual completion of unseen regions is a separate future feature.
