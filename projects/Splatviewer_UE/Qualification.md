# Qualification gates

All statuses initially NOT RUN. Do not infer UE 5.9 compatibility from earlier engine releases.

- Build: Development Editor, Development Game, Shipping.
- Runtime: load external PLY from Unicode paths, cancel, unload, reload 20 times.
- Stereo: OpenXR with instanced stereo off/on; inspect both eyes at rest and during motion.
- Fidelity: SH0 and SH3, quaternion and covariance conversion, opacity, metric scale, exposure and tonemapping.
- Hybrid: opaque mesh depth and transparent UI.
- Performance: identical scenes, camera paths, render resolution and refresh rate; record CPU/GPU P50/P95/P99, dropped frames, reprojection, RAM and VRAM.
- Baseline: pinned Guwinston UE renderer, same machine and headset. Unity is historical only.
- 4D: separate gate after static renderer qualification; distinguish PLY sequences from native 4D representations.
- Licensing: pin commits and review notices before copying code. No unlicensed or proprietary binaries in public repository.

Initial target: 90 Hz (11.11 ms frame budget), subject to headset capabilities. No benchmark results yet.

## Active scope and renderer selection — 2026-12-06

Unreal only. StableSplat owns preparation; Unreal owns runtime import,
streaming, GPU selection, rendering and interaction. Keep original PLY and
source identity separate from renderer-private packed order. Static and
mechanically deformable assets have different simplification restrictions.
Four independent budgets: visual geometry, appearance attributes/SH,
transport, and mechanics. Do not couple physics resolution to visible count.

### Native Epic discovery

UE5.9 Preview documentation confirms editor PLY import via Gaussian Splat
Asset. UEFN technical documentation describes cluster LOD but does not
establish parity with the installed engine. Do not assume a plugin path,
public runtime import API, source identity, or arbitrary buffer mutation.
On the actual installed UE5.9 machine, from the repository root:

    python tools/unreal/physics/audit_renderer_plugins.py --engine-root "C:\Program Files\Epic Games\UE_5.9" --out epic-inventory.json

Optional --project-root inventories project plugins too. The script records
Build.version, descriptor digests, module types and source navigation hints;
it exports no source text and does not modify the installation. Binary-only
plugins or no matching descriptors are explicit results, not a feature failure.
Inspect the actual runtime/editor module boundaries, file decoders, cluster
serialization, GPU resource ownership, culling and view-family entry points.
https://dev.epicgames.com/community/learning/tutorials/vyPx7/unreal-engine-projections-gaussiennes-dans-l-unreal-engine-5-9-preview
https://dev.epicgames.com/documentation/fortnite/gaussian-splats-technical-reference-in-uefn

### OpenSplat4D source audit

Pinned 683db2fdce084aa020ab4cc496bf5ac146881fa6, 0.3. Descriptor declares
EngineVersion 5.8.0, runtime NanoGS and OpenSplat4DRuntime plus fracture
module and editor modules, Win64 only. README reports testing on 5.9;
this is not a local build result. GaussianSplatAsset.h/.cpp expose
InitializeFromSplatData and LoadFromO4DFile in runtime code; construction
packs positions as float32 and color/SH as float16. Native LOD hierarchy
construction is WITH_EDITOR. The .o4d v2 loader reconstructs the asset from
raw records, not an assured persistent LOD/lineage exchange. Before using
it with arbitrary input, review bounds/overflow, archive errors and memory
limits: it reads the whole file and allocates from declared splat count.
Do not advertise packaged external PLY or dynamic hierarchy rebuild based
on the editor factory or the .o4d entrypoint. Review runtime component API
and explicit source-to-packed mapping before writing an adapter.
ClusterCulling.usf selects ancestors per leaf and CompactSplats.usf consumes
selection; test disjoint cut, deformed bounds and shared stereo selection.
Source review is partial, not native compilation.

### Existing lab limitation

PrepareRenderer.ps1 copies a pinned plugin into a disposable lab, but
SplatLabGameMode currently constructs FGuwinstonRenderer for -Splat and
-Splatviewer appearance uses its existing path. Preparing OpenSplat4D or
NanoGS does not constitute a working alternative viewer. No automatic
renderer fallback or claim of runtime readiness until explicit adapters.
Guwinston remains reference; do not enable Epic/OpenSplat4D by default.

### Ordered delivery gates

V1: external PLY path in packaged desktop and OpenXR, correct scale and
source identity, unload/reload and logs. V2: static LOD/streaming and four
budgets (no physics needed). V3: verified sidecar bindings and RDG/GASP
transport on a real asset. V4: native hand contacts/physical solver. V5:
adaptive anatomy and learned solver only after reference measurements.
Use the same asymmetric fixtures, SH0/SH3 assets, cameras and 1–10M splat
scenes across candidates. Record runtime capability as not_run until tested.

### UE5.9 release / context panel and relighting discovery — 2026-12-20

UE5.9 release is now the next target. Earlier Preview records remain historical.
See AppearanceRenderingPlan.md for pinned GaussFX/StarLightGS source audit,
optional candidate labs and inspector acceptance criteria. No upgrade or
activation of the shipped Guwinston renderer, no new physics integration, and
no native compile or Quest qualification performed by this source-only phase.
