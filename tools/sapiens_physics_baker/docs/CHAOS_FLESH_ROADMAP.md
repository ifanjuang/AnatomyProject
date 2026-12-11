# Chaos Flesh integration roadmap

Verified against:
- Unreal Engine 5.9 Chaos Flesh overview and quickstart;
- Epic Chaos Flesh muscle tutorials (5.5 / 5.6 workflow);
- Masanti, *Flesh Simulation with Application to Character Animation* (University of Bern, 2020), based on Stable Neo-Hookean flesh simulation.

## Decision

Chaos Flesh is the preferred future Unreal-native volumetric solver for the Human Asset Physics stage.

It does **not** replace:
- Sapiens / ml-sharp Appearance;
- Scale Lock;
- SAM 3D Body / MHR structural fitting;
- observed-surface correspondence;
- the sparse controller representation used for interaction and fallback.

It replaces or complements the custom soft-volume runtime only after the structural body has been generated and validated.

The intended hierarchy is:

    Observed Appearance
      Sapiens surface or ml-sharp GS
                |
                v
       SAM3D Body / MHR
       complete structural body
                |
                v
            Scale Lock
                |
                v
      structural volume builder
       Core / Soft / Surface
                |
          +-----+------+
          |            |
          v            v
    lightweight     Chaos Flesh
    proxy runtime   tetrahedral solver
          |            |
          +-----+------+
                |
                v
       observed render surface

## Why Chaos Flesh fits this project

Chaos Flesh is explicitly built around:
- tetrahedral volumetric simulation;
- skeletal/kinematic constraints;
- low-resolution realtime simulation;
- cached higher-resolution offline simulation;
- surface bindings from tetrahedral simulation to render meshes;
- per-particle mass/damping;
- incompressibility/rest-state controls;
- environment collision;
- muscle/fat coupling workflows;
- ML Deformer training from cached simulation.

This matches the architecture already chosen for the baker:
- dense visible geometry is rendering/observation;
- sparse/low-resolution volume is mechanical state;
- skeleton drives the structural volume;
- render geometry follows the mechanical solution.

## Input geometry for Chaos Flesh

Do **not** tetrahedralize the raw observed Sapiens surface directly as the primary body volume.

Reasons:
- monocular surface may be partial;
- self-contact can create open/ambiguous regions;
- clothing is not the body;
- visible surface is not guaranteed closed/manifold;
- ml-sharp is a Gaussian representation rather than a closed body mesh.

Preferred source:

    MHR complete body envelope
        -> closed mechanical surface
        -> volumetric/tetrahedral representation

The observed Sapiens/ml-sharp surface remains the visual target and is attached through correspondence/bindings.

## Layer mapping

Current internal layers map naturally to Chaos Flesh concepts:

    Skeleton
       -> kinematic / skeletal constraints

    CoreLayer
       -> stable inner region / strong skeletal attachment

    SoftLayer
       -> passive deformable tetrahedral flesh volume

    SurfaceLayer
       -> outer mechanical boundary

    ClothingLayer
       -> separate shell / future cloth or independent soft layer

For the first Chaos Flesh implementation, use a passive flesh model rather than pretending that inferred layers are anatomically exact muscles.

## Active muscles: later phase

Epic's muscle workflow uses explicit muscle volumes, origins, insertions, fiber fields and activation parameters.

Our current single-image reconstruction cannot reliably infer those anatomical structures.

Therefore:

### Phase CF-1 — passive flesh

Use:
- MHR body;
- skeleton;
- region-dependent material priors;
- low-resolution tetrahedral Soft/Core volume;
- kinematic constraints;
- volume preservation;
- collisions;
- surface binding.

Goal:
- compression;
- jiggle;
- shear;
- soft contact;
- plausible volume response.

### Phase CF-2 — procedural muscle groups

Optional non-medical structural priors:
- biceps/triceps-like upper-arm groups;
- quadriceps/hamstring-like thigh groups;
- calf;
- chest;
- gluteal region;
- selected torso groups.

These are simulation control volumes derived from the skeleton/MHR regions, not medical reconstruction.

Each procedural group needs:
- explicit origin;
- insertion;
- fiber direction;
- activation channel;
- uncertainty/provenance.

### Phase CF-3 — active Chaos Flesh muscles

Use Epic's muscle activation workflow:
- muscle tetrahedra;
- origin/insertion selections;
- fiber fields;
- per-muscle activation parameters;
- sliding/fixed-length spring constraints for muscle/fat coupling where appropriate;
- animation-curve-driven activation.

Only enable this mode when procedural/anatomical muscle volumes have passed validation.

## Stable Neo-Hookean reference

Masanti's thesis is useful as a solver/material validation reference.

Key implications:

### Near-incompressibility

Flesh/fat/muscle are commonly modeled with high Poisson ratios approaching 0.5.

That means our material presets should prioritize:
- strong resistance to volume loss;
- controlled shear/compression;
- stable recovery toward rest state.

Do not expose a raw Poisson ratio slider as the only UX control.

User-facing controls should remain intuitive:

    Softness
    Volume preservation
    Damping
    Jiggle
    Attachment
    Sliding

Advanced mode may expose solver/material constants.

### Stability

The Stable Neo-Hookean formulation is valuable because it targets:
- rest stability;
- inversion stability;
- reflection stability;
- singularity-free behavior.

We should use these properties as validation criteria for extreme contact/deformation tests even if Chaos Flesh uses a different internal constitutive implementation.

### Resolution

Higher volumetric resolution improves smoothness but increases computational cost sharply.

Therefore preserve the existing architecture:

    high-resolution visual surface
            !=
    low-resolution mechanical volume

Never make render/GS density determine simulation density or mass.

## Material gradients

The existing project requirement remains mandatory:
no abrupt mechanical-property boundaries.

Material fields should be continuous across regions.

Generate per-tet/per-particle fields from:
- skeleton distance;
- MHR region;
- semantic confidence;
- Core/Soft radial coordinate;
- geodesic smoothing.

Examples:

    stiffness(x)
    damping(x)
    incompressibility(x)
    attachment(x)
    mass_density(x)

Use smooth interpolation near joints and between regions.

## Scale Lock dependency

Chaos Flesh must only be authored after Scale Lock.

All physical quantities depend on scale:
- body dimensions;
- tet edge lengths;
- collision radii;
- mass/volume;
- gravity response;
- constraint lengths;
- muscle origin/insertion distances.

Contract:

    Appearance
       -> Scale Lock
       -> Structural Body
       -> Chaos Flesh authoring

If the user changes known height, the volumetric Physics artifact must invalidate.
Appearance inference does not need to rerun.

## Recommended runtime modes

### Lightweight interaction

Use the current sparse Physics proxy.

Advantages:
- fast;
- predictable;
- suitable for direct VR grabbing/deformation experiments;
- independent from experimental Chaos Flesh details.

### Chaos Flesh realtime

Use low-resolution tetrahedral volume.

Suitable for:
- passive soft-body response;
- richer contact;
- physically plausible volume preservation.

### Offline HQ / cache

Use higher-quality Chaos Flesh simulation and cache the result.

Optional:
- train ML Deformer from the cached deformation;
- use ML Deformer for high-quality realtime playback.

This matches Epic's documented low-resolution runtime / high-resolution cached workflow.

## Render binding

Chaos Flesh must deform the mechanical representation, not replace the Appearance representation.

Sapiens:

    Chaos Flesh tet volume
        -> surface/controller deformation
        -> observed Sapiens mesh

ml-sharp:

    Chaos Flesh tet volume
        -> sparse embedded/control deformation
        -> Gaussian means/covariance transform

The ml-sharp path requires a dedicated deformation backend rather than converting the GS permanently to a render mesh.

## Data to add to Physics artifact

Future Physics schema should reserve:

    chaos_flesh:
      source_body_sha256
      scale_hash
      tet_vertices
      tet_indices
      material_fields
      kinematic_selection
      surface_bindings
      region_ids
      solver_preset
      authoring_version

Optional muscle phase:

      muscle_groups
      origin_selections
      insertion_selections
      fiber_directions
      activation_channels
      confidence

Do not bake Unreal-specific Dataflow graph objects into the portable scientific cache.
Generate UE authoring assets from this portable intermediate representation.

## UE implementation strategy

Preferred:

    external baker
       -> portable volume/proxy data
       -> .sphys
       -> UE authoring/import layer
       -> Chaos Flesh asset / Dataflow setup

Do not move SAM3D/MHR/tetra preprocessing ML into Unreal.

UE owns:
- Chaos Flesh asset creation/consumption;
- runtime solver;
- collisions;
- skeletal driving;
- render deformation;
- caches / ML Deformer integration.

External baker owns:
- body observation;
- complete structural fit;
- scale;
- region/material priors;
- portable volume inputs.

## Validation suite before enabling by default

Required tests:

1. Rest stability
   - no drift/shrink without load.

2. Gravity
   - plausible sag without collapse.

3. Compression
   - volume largely preserved.

4. Large deformation
   - recovery without explosive instability.

5. Joint motion
   - no abrupt stiffness changes at elbow/knee/shoulder/hip.

6. Contact
   - stable external pressure.

7. Scale invariance
   - same normalized behavior at different known subject heights after physical parameter scaling.

8. Partial-photo reconstruction
   - inferred hidden body supports Physics but never overwrites observed visual geometry.

9. Clothing
   - loose outer shell does not become body volume.

10. GS deformation
    - Gaussian positions/scales/covariances remain coherent under the same structural deformation.

## Current priority

Do not integrate Chaos Flesh into the runtime before the Appearance path is validated in UE 5.9.

Order:

    1. .sapp Sapiens rendering
    2. .sapp ml-sharp rendering
    3. Scale/axis validation in UE
    4. existing sparse Physics proxy validation
    5. portable closed MHR volume generation
    6. Chaos Flesh passive prototype
    7. surface/GS deformation binding
    8. active procedural muscle experiments
    9. optional cached HQ -> ML Deformer

This keeps the development testable and prevents solver complexity from hiding basic geometry/scale errors.
