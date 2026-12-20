# UE 5.9 — asset inspector and renderer research (2026-12-20)

Scope: runtime visualization, imported material attributes, lighting and reversible
render settings only. Geometry, maps, segmentation, UV fitting, albedo estimation,
de-lighting, and learned material completion are produced by Sharp2 / Human Asset
Baker outside UE. Physics is a separate later integration; no simulation change
in this phase. Unlit photographic appearance is immutable reference, with explicit
color transfer / tone mapping qualification. SH0 is not synonymous with unlit.
Do not mutate or relight source photographs as if they were measured albedo.

## Audit of the current monorepo

Reviewed main e1767bf9473d85a17a6bf02f161cd8a9b298dfc8, AGENTS.md,
ARCHITECTURE, ROADMAP, dependency pins, viewer source and the research notes
(SHARP2_HD_IDENTITY_REVIEW, SHARP2_REVIEW, SHARP2_RESEARCH_AND_DECISIONS), 9F
SPTEX pilot, physics/binding and streaming interfaces. Existing architecture:

- FSplatFolderAsset inspects static/ordered PLY sequence and candidate sidecars.
  Every immediate PLY is a frame. Do not silently interpret sidecars as bound
  materials/physics or import a mesh PLY as a sequence frame.
- ASplatLabGameMode owns active/pending/deferred sequence state, source scale,
  pacing, cache and optional Guwinston GPU prewarm. Keep backend resource life
  separate from UI. Submitted does not imply GPU complete or presented.
- AHumanAssetAppearanceActor loads .sapp directly: Sapiens DynamicMesh preview
  with emissive vertex color and ml_sharp native GS. A proxy fallback is clearly
  warned. It is not a MetaHuman importer or PBR material loader.
- The XR pawn's trigger navigation, grip reservation, neutral rearm and tracking
  filters are retained. The library used UMG with explicit gamepad navigation
  rather than a pointer; native Widget Interaction is the next reusable UE
  component for mouse-like VR sliders and scroll gestures.
- The 9F RGB-only SPTEX pilot is experimental. Existing UV0/UV1/UV2 provenance,
  source identity and material/physics validation gates remain authoritative.

## Source review (actual checkouts, no third-party code copied)

- **Guwinston** `40e453e8bd6f058690e250c6d154237f80a5ed2b`, MIT.
  Unchanged upstream HEAD on audit. Our pinned patch set adds async preparation,
  row mapping and GPU cache / fences. Keep as reference for external PLY and SH.
  Component exposes splat scale but changes must be threaded through the
  renderer's activation and cache model. Existing code remains the production
  candidate, not qualified.
  https://github.com/guwinston/UEGaussianSplatting
- **GaussFX Renderer** `6ca75cfe250038a27e6be1307e556212c3dd7c32`, MIT,
  with StarLightGS notice in the Substrate shader. Published Dec 2026; source
  targets UE5.8 and uses private Renderer/Internal and Renderer/Private headers.
  GaussFXRenderer.cpp has GBuffer and adaptive Substrate passes, per-view
  tile compute, depth/velocity composite. GaussFX.h exposes RegisterEffect,
  AddInstance, and ReleaseEffect in the game thread. The PLY factory is editor
  only; it decodes DC or RGB, scale, rotation, opacity, shuffles rows, and does
  not import higher-order SH. The renderer uses global roughness and default-lit
  surface, fitted surface depth/normal and 50% coverage; this is not full skin
  SSS or per-texel PBR. Baked colors must not be relit as albedo by default.
  Rigid effect motion vectors do not establish nonrigid or frame-sequence
  coherence. High-priority candidate for experimental mesh/GS GBuffer/depth/
  velocity integration, no replacement of our source-reference path.
  https://github.com/cyberhirsch/GaussFX-Renderer
- **StarLightGS** `c75e514fa5f0fc08cfe50667fc2ef111bcf8d415`, MIT
  (also inspect bundled happly and other notices before redistribution).
  GSplatImporter/Exporter and GSplatImportData expose nx/ny/nz, high-order SH,
  metallic and roughness; the editor import path supports optional gamma,
  swizzle and alpha flags. Relighting needs real material attributes / normals.
  GBuffer/Substrate and native shadows merit testing with externally generated
  material attributes. No proof of runtime PLY, SPTEX UV, UE5.9 build or
  stereo. https://github.com/CoSTAR-National-Lab/starlightgs
- **OpenSplat4D** `683db2fdce084aa020ab4cc496bf5ac146881fa6`, Apache-2.0 plus
  third-party notices. Already pinned in this repository; no upgrade needed.
  0.3 runtime NanoGS/4D, cluster LOD, O4D loading, v2 native-4D limitations and
  editor sequence import requiring consistent row counts. Fracture dependencies
  are unnecessary for this UI and physics is out of current scope.
- **UnrealGaussianSplatting** `a00d2211c4a02805d49e7b67bd08b3ac0960e090`
  (Apr 14, UE5.5.4 per README). External runtime PLY, SH and standalone
  editor details inspector are useful comparisons. No license file in root
  tree; no code reuse and no new dependency.
  https://github.com/laiwei0304/UnrealGaussianSplatting
- **XRCore** `5f5d83da6d461d8de1f34b9ae80413c66adfa025`, MIT. Source has an
  OpenXR laser component and interaction system largely intended for multiplayer
  interaction and replicated grabbing. No reason to replace our current
  navigation or add dependency for two UMG panels. Use native WidgetComponent
  and WidgetInteractionComponent; compare pointer techniques when extending UI.
  https://github.com/V4C38/ue5-xrcore
- **Epic UE5.9 release** (Dec 10): native Gaussian Splat plugin with automatic
  clusters and SH0–3. It remains experimental, unlit, writes neither scene depth
  nor velocity and imports PLY/SPZ as assets. Need packaged external-file path,
  source identity, compatible masks and stereo test. Keep it as a comparison.
  https://dev.epicgames.com/documentation/unreal-engine/gaussian-splats-technical-reference-in-unreal-engine
- **GTAvatar** (see linked 9F research): UV continuous surfel materials /
  custom rasterizer. Reference for externally prepared SPTEX texture binding
  and relightable attributes; training/texture estimation outside UE.
- **DLSS**: NVIDIA lists official DLSS 4.5 plug-in for UE5.9 Preview 2 (beta).
  RTX 4090 supports SR/DLAA but actual UE5.9 release and stereo/GS path require
  validation. DLSS 5 Neural Rendering official launch hardware is RTX 50;
  NVIDIA developer forum reported no public SDK Nov 9. Keep an optional future
  post-processing interface, no unsupported binary installation.
  https://developer.nvidia.com/rtx/dlss
  https://forums.developer.nvidia.com/t/official-dlss-5-neural-rendering-plugin-access-for-unreal-engine-5-8-2/382731

GaussFX and StarLightGS pins are added to RendererCandidates.json and can be
prepared in separate external labs with PrepareRenderer.ps1. This only imports
the plug-in into a disposable project; current -Splat / -Asset still require
Guwinston, until a backend adapter is qualified. Do not enable both candidates
in the same project; no code or binary from these repositories is redistributed.

## Coordination with parallel work

Rebased on 2b2353dc105d345f01834878212cddadd41b1e1a after PRs #22 and #23.
The newly documented [Atelier 3D](../../docs/ATELIER_3D_UI.md) calls for
reference photo/asset A/B comparison with camera and revision binding, and
independent render mode selection. The runtime active-asset inspector here
is complementary. No photo matching, reconstruction or physics functionality
is changed. Future desktop comparison reuses the same active asset and
rendering capability model; it does not couple comparison layout to shading.
The older Splatviewer_VR dev/unreal-5.9 tip 3fa9a054 is already an ancestor
of the imported main 0c547914; no separate changes are imported.

## First UI phase

Reuse native UMG and current input bindings. Active inspector reads a game-thread
snapshot, separately from selection in the browser and pending load. Shows
actual representation (static PLY / PLY sequence / .sapp GS / observed mesh),
submission state, pending file, source/display scale, target FPS, payload
estimates/unknowns and cache. No model is assumed from sidecar filenames.
Animation controls appear only for a valid sequence, and async playback is
gated by the backend. Scale and cancel use existing GameMode APIs.
Menu state is shared for movement blocking / neutral re-arm; do not activate
mathematical or physical transforms through panel focus changes.

Next UI increments: independent renderer-advertised capabilities and
representation selection (including MetaHuman once imported), per-asset
reversible visual settings, lighting preset and quality preset independently,
native pointer/slider input and seek control. Start with real Unlit controls,
then pre-authored cooked material instances / external map loading and HDRI
SkyLight, using DynamicMesh and MetaHuman mesh path. PBR GS requires a separate
GBuffer/relight adapter once SH, depth, normals, identity, per-eye and material
provenance checks pass. Never store placeholder controls as active settings.

## Native qualification

No native compilation, headset or performance claim in this branch.
UE5.9 release: Development Editor / Game / Shipping, packaged PLY and .sapp,
empty state, selected vs active, static/sequence, pause/cancel and failure,
scope of menu inputs and stick neutral rearm, independent panel toggle and
desktop layout at different resolutions, Quest 3 both eyes and readability.
For shaders test SH0/SH3/source-color fidelity, actual supplied albedo vs
photographic RGB, camera depth, translucent hair/edges, normal / roughness
mips, two-eye SSS, LOD coherence, motion vectors and SR/DLAA with actual
sequences. Avoid screen-space SSS assumptions in Forward. Compare native
resolution at 72 and 90 Hz using real GPU and dropped frame timings; no frame
generation in VR baseline.
