# Human Asset Baker

The folder still uses the historical `sapiens_physics_baker` name while the architecture is being refactored.

The canonical design is no longer Physics-first and no longer assumes Sapiens Pointmap is the only geometry source.

Read first:
- `ARCHITECTURE_DECISION.md`
- `docs/ADR-001-appearance-first-physics-optional-video.md`
- `docs/ADR-002-automatic-scale-resolution.md`
- `docs/ADR-003-observed-visual-structural-body.md`
- `docs/PROVIDER_COMPATIBILITY.md`
- `docs/WINDOWS_BATCH_UI.md`
- `docs/WINDOWS_UI_RUN.md`

## Current architecture

Primary visual geometry:

    Sapiens Pointmap
          OR
    ml-sharp Gaussian Splats

Optional shared metric/depth expert:

    Depth Pro 2

Human observations:

    Sapiens Matte
    Sapiens Segmentation
    Sapiens Normal
    Sapiens Pose on demand

Structural completion:

    SAM 3D Body -> MHR

Optional Physics:

    MHR correspondence
      -> Skeleton / Core / Soft / Surface proxy

## Non-negotiable rules

1. Observed visual geometry remains the source-fidelity representation.
2. MHR is structural support and must not overwrite clearly observed geometry.
3. No application-level person crop is required.
4. Partial-body images are valid.
5. Scale is locked before Physics.
6. User-entered body height is authoritative when provided.
7. Unlit/source appearance is the default render truth.
8. Albedo/PBR maps are alternate precomputed render layers.
9. Ngeom, Nsapiens, Nphys and Ndetail remain distinct.
10. Physics does not depend on Albedo/Ndetail/PBR data.
11. Full structural-body completion and unseen visual completion are separate features.
12. Video is Appearance-only initially.

## Current implementation state

Implemented:
- ML-free orchestrator and isolated process runner;
- deterministic dependency-aware cache;
- Sapiens segmentation/matting/pointmap/normal workers;
- Sapiens Pose 308 on-demand path;
- two primary geometry engines: Sapiens Pointmap or native ml-sharp GS;
- optional Depth Pro 2 metric/depth expert for either geometry engine;
- confidence-aware Sapiens + DP2 observed-geometry fusion;
- native ml-sharp PLY preserved as visual truth;
- SAM 3D Body initialization and conservative MHR refinement;
- neutral MHR stature from fitted identity + fitted 68 MHR scale parameters;
- Scale Lock before Appearance/Physics, including user-height calibration;
- MHR/Sapiens robust Sim(3) alignment;
- low-LOD MHR Physics proxy;
- observed controller binding refined to MHR triangles with barycentrics and interpolated skin weights;
- optional Marigold Depth/Normal/Albedo workers;
- automatic semantic SSS mask + Unreal Specular prior maps in Appearance assets;
- provider-neutral canonical `render.albedo`: verified Sapiens2 Albedo when available, otherwise Marigold V2;
- canonical `render.roughness`: Genesis 9 transferred prior when available, otherwise conservative Sapiens semantic fallback;
- Marigold provider-major batch grouping by aspect-safe target resolution;
- native `.sapp` Appearance package;
- Physics `.sphys` package referencing Appearance and Scale Lock;
- provider-major batch scheduling for Sapiens, ml-sharp, Depth Pro 2 and Marigold;
- full-frame video extraction with no application crop;
- native Depth Pro 2 temporal video inference using its official video API;
- per-frame Appearance packages plus a clip manifest;
- functional PySide6 Windows queue/batch frontend;
- Windows packaging as separate GUI + console batch executables;
- UE shared runtime parser accepting both `.sapp` and `.sphys`;
- UE baker subsystem reporting separate Appearance/Physics paths;
- GitHub CI for Python syntax, graph contracts, Scale Lock, containers and static UE bridge checks.

Still to implement or validate:
- compile/test the UE C++ changes against the user's actual UE 5.9 installation;
- UE Appearance renderer/preview path:
  - Sapiens mesh + source texture;
  - native ml-sharp GS + manifest global scale;
- full dense per-pixel MHR correspondence raster; controller bindings already use triangle barycentrics;
- render-layer asset plumbing beyond current raw optional Marigold maps:
  - explicit Ndetail derivation;
  - Roughness/Specular/SSS/Thickness/AO providers or priors;
- integrated 3D preview/debug views in the Windows UI;
- per-item Advanced overrides in the Windows UI;
- clip-level known-height calibration for video; V1 intentionally rejects per-frame height calibration;
- temporal stabilization for Sapiens/Marigold observations beyond DP2's native temporal depth;
- persistent 4D topology / temporally coherent ml-sharp GS, which is not implied by current video support;
- unseen visual appearance completion; structural MHR completion exists, but hidden texture generation is a separate future feature;
- provider runtime smoke tests on the target Windows/CUDA machine with the real checkpoints.

## Process rules

- orchestrator imports no Torch/CUDA/ML packages;
- heavy providers run in disposable child processes;
- process exit is the primary VRAM cleanup mechanism;
- batch execution is provider-major where possible;
- cache keys include source hash + provider/model/settings;
- changing post-processing must not rerun expensive inference unless its dependency changes.

## Coordinate rule

All provider outputs must be mapped back to source-image coordinates.

Internal resize/padding is allowed only as provider preprocessing.

Do not fuse raw tensor indices from different providers unless their source-space mapping is explicitly known.

## Rendering

### Unlit / Photo
Use source appearance or native ml-sharp appearance.

### Relight / PBR
Use precomputed optional layers such as:
- Albedo;
- Ndetail;
- Roughness;
- Specular/F0;
- SSS;
- Thickness;
- AO.

Switching renderer does not rebake the asset.

## Physics

Physics is generated only from an accepted, scale-locked Appearance/structural state.

The visual representation is not the mass-carrying mechanical mesh.

Mechanical direction:

    MHR skeleton
      -> core influence
      -> Core / Soft / Surface proxy
      -> observed visual controllers/correspondence

Scale changes invalidate Physics because lengths, volumes, mass and inertia are scale dependent.
