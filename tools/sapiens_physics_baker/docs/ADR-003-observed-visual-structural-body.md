# ADR-003 — Observed Visual and Structural Body are separate representations

Status: Accepted  
Date: 2026-11-30

## Principle

The system represents one person with two different models:

### Observed Visual

What the source image/video actually supports.

Examples:
- Sapiens Pointmap surface;
- ml-sharp Gaussian Splats;
- source RGB / native GS appearance;
- observed matte/segmentation/normals.

Goal:
- maximum fidelity to the source.

### Structural Body

What the system infers is the human body behind the observation.

Primary representation:
- SAM 3D Body initialized/refined MHR.

Goal:
- stature;
- articulated skeleton;
- skinning;
- hidden/out-of-frame body completion;
- mechanical support for Physics.

## Non-negotiable rule

Structural anatomy must not overwrite clearly observed visual geometry merely to make the subject more template-like.

Examples:

- a loose sleeve remains visually loose;
- a jacket surface is not collapsed onto the MHR arm;
- a visible belly/clothing silhouette is not replaced by a generic MHR torso;
- GS positions are not globally warped toward the template just because MHR is cleaner.

The structural model lives behind the observed visual representation.

## Correspondence, not replacement

The bridge between both representations is a correspondence field.

Preferred MHR-derived correspondence stores:
- MHR triangle ID;
- barycentric coordinates;
- body region;
- skin weights;
- structural bone influences;
- visibility state;
- confidence.

This supports:
- attaching observed controllers to bones;
- transferring skeletal motion;
- propagating mechanical deformation;
- keeping clothing/shell geometry distinct from body tissue.

## Observed vs inferred state

Surface/body data should distinguish at least:

    OBSERVED
    INFERRED_OCCLUDED
    INFERRED_OUT_OF_FRAME
    UNKNOWN

Render and Physics may use these states differently.

Observed visual geometry has highest fidelity priority.

Inferred structural geometry may be used for:
- hidden support;
- full skeleton;
- body completion;
- Physics.

It is not automatically rendered.

## Full-body completion

Two independent options:

    [ ] Complete body for Physics
    [ ] Complete unseen appearance for Rendering

The first uses MHR and structural priors.

The second is a separate appearance-generation problem and must not be implied by MHR completion.

## Partial source images

No full-body requirement exists.

Portrait/bust input is valid.

MHR may infer a complete body for scale or Physics while the renderer continues to display only the observed region.

Physics should eventually support:
- observed-region mechanical extent;
- full inferred-body extent.

## Render independence

Rendering modes consume the same accepted observed geometry but different appearance layers.

### Unlit
Use source-faithful appearance.

### Relight/PBR
Use estimated Albedo/Ndetail/material maps.

Changing render mode must not alter:
- scale;
- MHR structural fit;
- Physics;
- observed geometry.

## Physics independence

Physics consumes:
- scale-locked structural MHR;
- MHR skeleton/skinning;
- observed-to-MHR correspondence;
- Nphys/contact information;
- optional observed shell/controllers.

Physics does not consume:
- Albedo;
- source RGB;
- Ndetail;
- PBR textures.

## Cache/invalidation

Changing:
- Albedo;
- Ndetail;
- Roughness;
- render mode;

must not invalidate Physics.

Changing:
- visual geometry;
- scale;
- MHR structural fit;
- correspondence;

may invalidate Physics.

This dependency separation is required in both cache keys and UI.
