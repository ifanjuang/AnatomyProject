# Splatviewer UE — qualification lab

Target: Unreal Engine 5.9 Preview, Windows x64, DX12 SM6, OpenXR.
This is the sole active viewer target; the historical Unity project is retained unchanged. No third-party code or binaries are redistributed here.

## Atelier 3D

The proposed desktop comparison starts with one photograph and one 3D asset with a matched camera, using the existing Unlit reference mode. The comparison modes, camera behavior and acceptance checks are described in the [Atelier 3D interface decisions](../../docs/ATELIER_3D_UI.md). The optional [Newton integration](../../tools/unreal/physics/NewtonUE.md) starts with offline replay of a deformable proxy.

Le [template Chaos Flesh UE 5.9](Plugins/AnatomyFleshRig/README.md) fournit un acteur expérimental pour choisir une pose fixe ou un clip squelettique, puis déplacer une sonde de contact. MetaHuman peut fournir le squelette du corps si le volume Flesh et le clip ciblent le même rig.

## Qualification order
1. guwinston/UEGaussianSplatting: current reference renderer and direct external PLY path.
2. Epic Gaussian Splat Asset: audit the actual installed UE5.9 plugin; editor import alone is not runtime loading.
3. YuanBaoSMadLab/OpenSplat4D: hierarchical LOD and 4D; compare against NanoGS.
4. External MLSLabs and XGRIDS only if compatible binaries and usage terms are available.
5. UEPointForge: no code reuse until license is established.

Run the environment audit from PowerShell:
```powershell
& ./tools/unreal/Audit.ps1 -EngineRoot 'C:\Program Files\Epic Games\UE_5.9'
```
Record exact engine changelist, compiler, driver and candidate commit before compiling. This lab has experimental viewer and XR code, but no packaged UE5.9 or headset qualification. See Qualification.md for the local native renderer inventory command.

Acceptance: packaged external PLY loading, both eyes, deterministic idle rendering, SH0/SH3 fidelity, metric scale, unload/reload, frame-time and memory comparison with Unity. No renderer selected until measured.


## Folder asset V1

One asset = one directory. Its immediate PLY files are frames, sorted by
ASCII natural numeric filename order (case-fold ASCII; original UTF-16
filename breaks ties). No recursion: library directories, LODs, alternate
takes and caches must not contribute PLY files to the same asset directory.
A single PLY is static; multiple PLYs are independent animation frames.
Example:

    MyAsset/
      frame_0001.ply
      frame_0002.ply
      preview.jpg       (optional)
      appearance.sapp   (optional candidate)
      physics.sphys     (optional candidate)
      asset.json        (optional)

Optional UTF-8 JSON (at most 64 KiB):
    {"schema_version":1,"fps":30,"source_scale":1.0}

FPS range 1..240, omitted means unspecified; source_scale range 1e-6..1e6,
default 1, applied once after the backend's native units conversion. No
manifest paths, source digests, temporal correspondence or topology inferred.
A malformed manifest is rejected; no original files are changed. All direct
PLY files belong to the sequence; place other PLYs outside it. Maximum
100000 frames. Sidecar names are conventional and their presence is not
compatibility. Never activate physics or materials without frame-specific
provenance and binding checks.

Launch an existing Guwinston lab with -Asset="Q:\Assets\MyAsset" -desktop
or -vr. Existing -Splat and -Appearance remain supported separately.
USplatFolderAssetLibrary::InspectAsset and ASplatLabGameMode::OpenAssetFolder /
SelectAssetFrame are the Blueprint-facing shared UI entrypoints. Opens first
frame; manual frame selection preserves current placement, using synchronous
import. Submitted is not GPU-ready. See later sections for the experimental UMG, playback and auto-facing paths; no LOD activation yet. Native automation test:
Splatviewer.Library.FolderAsset (UE Editor required). No UE compile here.

## Fixed skeleton policy

If a qualified skeleton exists, capture its initial **posed** transforms
(not T/bind pose) in asset-local metric space when physics starts.
All bones are kinematic: no gravity, no contact-driven movement and no
ragdoll by default. Gravity acts on free soft tissue, clothing and other
deformable nodes. True rigid attachment nodes stay fixed to the captured
bone frames; compliant attachments retain their own stiffness/damping.
Do not freeze all vertices with bone weights. Global viewer grab/rotate/scale
changes placement of the entire asset, not the local skeletal pose.
Reset/restart captures the chosen initial pose explicitly. Playback remains
separate; interactive animation with moving bone targets is a future opt-in,
not implicit. Without qualified bone/attachment data, do not invent anchors.
The fixed_skeleton.py CPU reference supplies frozen attachment targets;
the gravity regression uses XPBD. Not yet connected to a live UE rig or solver.


## Experimental common Desktop / VR library panel

Enable the native UMG panel with `-LibraryUI -Library="Q:/Assets" -desktop`
or `-LibraryUI -Library="Q:/Assets" -vr`. The library option sets its first
directory; without it, use the loaded asset's parent, last saved directory
or project Saved directory. Existing launch modes remain unchanged without
-LibraryUI. Tab toggles the desktop panel; B toggles VR.
Same UMG widget, model and import API in both modes. Favorites and last
directory use a local SaveGame slot; no source files written. Direct child
folders only; select then open, or navigate parent. A selected folder with
invalid asset metadata is rejected rather than silently loaded.

VR controls superseded by the trigger-navigation profile below. Neutral required before axis actions repeat. Panel placed 1.5m in front of initial head yaw;
locomotion and global grab suspended until menu closes and inputs return
to neutral. No new hand contact dispatch. Desktop offers mouse buttons
and typed directory address. Keep legacy input bindings consistent with
current XR pawn; migrate to Enhanced Input as a coordinated later change.

Native tests: Splatviewer.Library.FolderAsset and
Splatviewer.Library.NavigationAndFavorites (no real user save changes).
CI CPU regression is not a native compile or Quest test. Actual panel
layout, controller action delivery and input isolation require UE5.9
editor and packaged headset validation. Current version displays metadata
and candidate sidecars, not preview textures. Manual frame selection uses
synchronous import or the explicitly enabled async backend. Auto-facing is described below; quality presets, hand-pointer and physics activation remain unavailable.


## Trigger navigation profile (active for -vr)

Either trigger: move the XR rig in inverse XYZ translation, keeping the
controller's virtual point fixed in the world. Below 2 degrees of filtered angular
change from trigger-down pose, rig rotation is constant. On crossing the
threshold, rebase without a rotation jump; subsequent hand rotation drives
inverse yaw/pitch/roll around that controller point. Rotation stays enabled
until trigger release. Threshold is editable (0.5..90 degrees). First
active trigger owns the gesture; right wins a simultaneous press. Tracking
loss or menu interrupts it, requiring neutral before another gesture.
Controller pose uses the existing adaptive pose filter in rig-local tracking space,
with exponential time-based response. Translation cutoff 6 Hz, rotation 4 Hz;
lower cutoff means stronger damping. Fast gestures automatically raise the
cutoff. The filtered controller remains the common pivot, so damping can
introduce a small temporary offset from the raw controller pose. No inertial
coasting after trigger release; tracking discontinuity or frame hitch rejects
the gesture and requires neutral. This is camera-rig movement, not an asset or skeleton transform. Full
pitch/roll may be uncomfortable; validate in Quest before qualification.

Grip: anatomy-only intent (IsAnatomyGripActive); no global grab or
rig movement. The signal is not yet a physical contact/grab solver.
Concurrent grip/trigger suppresses navigation and rearms at neutral.
The skeleton's posed local frames remain unchanged under gravity.

Right stick, menu closed: left/right cycles valid sibling asset folders;
up/down applies +/- multiplicative scale step (1.1 or reciprocal), clamped
to 0.01..100 placement scale; native source units remain unchanged.
Right stick, menu open: left/right selects an entry, up parent,
down enters selected directory without loading, click opens selected
asset or navigates a library folder. X favorite, Y favorites,
left stick click opens current folder. B toggles menu. A toggles experimental paced sequence playback on the patched -AsyncPly backend; synchronous backend reports unavailable. Stick chooses dominant axis and requires neutral to rearm.
No simultaneous locomotion/menu/physics interaction.

Legacy global grip navigation can be selected with -LegacyXRControls for
comparison (do not combine with the new library profile). Desktop stays
opt-in -LibraryUI. Native automation Splatviewer.XR.TriggerNavigation
covers inverse XYZ motion, angular dead zone, continuous threshold
entry, fixed pivot and release. Splatviewer.XR.TriggerDamping adds smooth
convergence, small-angle threshold, filtered pivot, reset and discontinuity
checks. Defaults are initial tuning values, not headset measurements.
UE build/headset tests remain NOT RUN.


## Experimental bounded asynchronous PLY preparation

Build a separate, disposable Guwinston lab:

    & ./tools/unreal/PrepareRenderer.ps1 -Candidate guwinston -LabRoot 'Q:/GS_Lab_Async' -WithAsyncPreparation
    & ./tools/unreal/Build.ps1 -EngineRoot 'C:/Program Files/Epic Games/UE_5.9' -ProjectPath 'Q:/GS_Lab_Async/guwinston/project/Splatviewer.uproject' -Editor

Launch the resulting UE editor game or separately packaged game with
`-Asset="Q:/Assets/MyAsset" -AsyncPly -LibraryUI -desktop -nohmd`
or `-Asset="Q:/Assets/MyAsset" -AsyncPly -vr`. The async flag is explicit;
if the patched backend is not installed, the folder request fails rather than
silently doing an expensive synchronous import. Direct -Splat and -Appearance
keep the previous diagnostic path.

Pinned source patch extracts the exact upstream compressed stream builder
into a plain CPU helper. A dedicated worker reads and validates binary
little-endian float32 vertex-first PLY, decodes and compresses without
UObject creation, editor dialogs, shadow/selection shell generation or
serialization copies. One job maximum; 512 MiB input, 3M vertices and
64 KiB header limits for this experiment. Trailing metadata is ignored,
not validated. Reject truncated vertex records, missing core properties,
nonfinite/extreme values, unsupported SH layout and unsupported endian.
This is not a general PLY security audit. These are input limits, not
a total RAM/VRAM cap. No source geometry changes or automatic downsampling.

Only the game thread publishes the new transient asset after successful
CPU preparation. The previous asset remains displayed during preparation
and on rejected/cancelled preparation. The old proxy owns its shared data
until render-thread teardown; the old transient asset releases its CPU
reference. A render-command fence limits overlap with the previous
release, but is not proof of GPU retirement or upload completion.
A cancelled worker drains without publishing; shutdown joins it.
No UObject/actor/world/renderer pointer is captured by the worker.

The library reports CPU preparation versus Submitted; it must not claim
Ready. Async frame switching now includes experimental paced playback described below. GPU-ready acknowledgement and resident-frame management remain separate gates. No physics binding, selection or shadow proxy in this fast path.
The pinned async and mapping features can now be prepared together from pristine source, alongside the separate radix bridge:

    & ./tools/unreal/PrepareRenderer.ps1 -Candidate guwinston -LabRoot 'Q:/GS_Lab_Combined' -WithAsyncPreparation -WithBindingMapping -WithDeformationLab -WithRadixBridge

The optional worker output is the actual packed-index to source-row permutation
from the shared upstream quantizer. Existing async playback does not request
or retain it yet. Combined patch installation does not activate deformation,
prove source identity, or qualify GPU execution. Native automation Splatviewer.Streaming.BoundedPreparation
is conditional on the patched plugin; test it in UE5.9. CPU CI tests the
patch mechanics and hash guards, not C++ execution. Actual UE5.9 build,
packaged GPU resource lifetimes, Quest performance and memory remain
unmeasured. Keep the existing renderer path for comparison.


## Experimental sequence playback and compressed RAM cache

Requires the pinned -WithAsyncPreparation build and -AsyncPly at launch.
A (Quest) or Space (desktop, menu closed) toggles playback. Opening the
library pauses playback. Desktop panel also exposes Play/Stop and FPS +/−.
The target FPS is asset.json fps, or an explicit fallback of 10
(overridable by -PlaybackFPS=...). It is a target, not a measured rate.

Prepare the next sequential frame on the single CPU worker immediately
after the prior submission and publish no earlier than the requested
period. Loop at the end; if preparation is late, hold the previous frame
instead of accumulating catch-up swaps. Stop discards any pending playback
request; a running upstream worker must drain before a new request can
start. No frame interpolation or dropped-frame strategy yet.
The render-command submission fence is not a GPU upload completion fence.

Compressed payloads are shared by the active transient asset and an
LRU cache. Count actual allocated array bytes plus the payload struct,
limit to 64 cached entries and min(configured budget, available physical
RAM/8). Default configured budget 512 MiB, -PlyCacheMiB=0 disables retained
cache; up to 8192 MiB. Cache lookup uses exact path, size and modification
time; immutable input required (not content-hash attestation). Recheck
revision before publishing. Evict old entries on access/insertion; this
is NOT a cap on peak process RAM, worker scratch, render-proxy references,
or VRAM. A cache hit skips PLY decode/compression, not GPU upload.
Unload drops the retained cache; swap preserves it. GPU residency and
GPU completion acknowledgement are subsequent work.

Native automation: Splatviewer.Streaming.SequenceClock and
Splatviewer.Streaming.PreparedPayloadCache (latter requires patched
backend). CPU CI does not execute these C++ tests. UE build, actual
playback rate, memory and Quest comfort still NOT RUN.


## Automatic asset facing

On successful direct PLY submission or a new folder asset, orient the view
once toward the center of the imported Gaussian positions. The local bounds
come from Guwinston's compressed payload and the actor transform supplies
the world-space center (including source scale). Do not alter source geometry,
placement or skeleton pose. In VR rotate only in world yaw about the tracked
eye position, not the room origin. Wait for menu closure, controller neutral
and release of navigation/anatomy input. No camera translation of the eye,
automatic zoom, or newly introduced pitch/roll. Desktop sets the view
direction toward the center. A degenerate horizontal target keeps the current
heading. Existing animation frame changes do not request recentering.
Disable automatic facing with -NoAutoFace; legacy XR controls are unchanged.
This is submitted-payload framing, not a GPU-readiness signal. Native
Splatviewer.XR.AutoFace regression is added but remains unexecuted until
the UE build. Actual HMD comfort and timing require headset qualification.

## Library preview

The optional preview.jpg file is displayed for the selected asset in the
common desktop/VR panel. One bounded CPU worker decodes JPEG, then the
game thread creates a transient texture. Selection changes discard stale
results; invalid or missing images remain hidden. Limits: 2 MiB compressed,
1024 x 1024 maximum decoded dimensions. No preview generation, no PLY
decoding, no writes into the asset directory. This is a supplied preview,
not an attestation of the current Gaussian render. Native automation
Splatviewer.Library.PreviewDecode is added; actual native UI and decoder
tests remain unexecuted pending compilation.


## Experimental retained static GPU snapshots

The pinned Guwinston ViewExtension merges packed immutable attributes into
persistent global buffers, then rebuilds all of them on a changed proxy set.
The optional static cache patch reuses the already-uploaded single-object
snapshot if the exact same immutable async CPU payload is still alive and
the higher-order SH setting matches. All nine pooled buffer references,
counts and zero single-object offsets are restored together. A cache hit
still follows the renderer's existing static-change path, including sort and
stochastic-history invalidation. The multiple-object path is unchanged.

Prepare a disposable lab using -WithAsyncPreparation -WithGpuStaticCache.
Binding mapping and the radix bridge may also be installed from the pinned
sources. The cache defaults to disabled. Set console variable
gs.LabStaticCacheMiB to a nonzero budget (0..4096 MiB) for qualification,
for example 512. The render-thread LRU holds at most eight snapshots and
charges requested static buffer bytes (22 bytes/splat + 32 bytes/chunk +
4 bytes/SH word + 4 bytes/SH codebook entry). It drops entries with expired
weak CPU payload identity and trims to the configured budget. No retention
of source actors or additional strong CPU payload references.

This is reuse of existing pooled GPU buffers on revisiting cached frames,
with optional future-frame pre-upload described below, not a physical VRAM residency guarantee,
and not a GPU completion or presentation signal. Eviction drops cache
references; active rendering, in-flight graphs, RHI and allocator pools may
retain resources beyond this budget. The upstream active buffer lifetime,
global sort and shaders are otherwise unchanged. Do not enable by default
until native tests measure memory and verify both eyes across repeated
frame changes, SH changes, cache budget reductions and unload/reload.
No UE compilation or device measurements have been executed here.


## Experimental next-frame GPU prewarm

Build with -WithAsyncPreparation -WithGpuStaticCache; launch with
-AsyncPly -GpuPrewarm and set gs.LabStaticCacheMiB to a positive budget.
Playback polls its single pending CPU preparation before the presentation
deadline and queues one immutable static snapshot on the render thread.
The upload helper is extracted from the exact pinned Guwinston source and
shared with the regular path. It preserves all nine streams, the SH mode,
counts and single-object offsets. No actor, active buffer, view history or
sort state is changed by prewarm. If the cache refuses an entry, ordinary
submission still works. Source changes and cancellation prevent publishing
the pending frame. A render-command fence orders the warm command before
publication and prevents unbounded queued warm commands; it is NOT a GPU
completion fence. This path remains opt-in and uncompiled.

Design references (not imported dependencies):
- Enndee/Splatviewer_VR: CPU preparation and adaptive neighbor windows.
- eccyan/GSeurat: prebaked payloads, page indirection and async transfers.
- DazaiStudio/4dgs-converter: independently accessible compressed frames.
- YuanBaoSMadLab/OpenSplat4D: hierarchical LOD and GPU culling.
- https://luma.gl/docs/api-reference/splats/streaming-and-residency :
  separate byte, row and traversal budgets.
- https://doi.org/10.1016/j.cag.2026.104598 : virtual memory for GS.

Keep the viewer's streaming policy separate from backend-owned allocations.
No inference, source data fusion or StableSplat modification in this viewer
increment. Future work: true GPU completion tickets, stereo activation,
persistent disk cache, neighbor policy and stable identity through LOD.


## Experimental next-frame GPU prewarm

The optional -WithGpuStaticCache patch also exposes a render-thread request
to upload the next immutable single-object payload before switching actors.
Use -AsyncPly -GpuPrewarm -GpuCacheMiB=512 (or another positive budget)
with the patched build. During playback, the CPU future is polled before
the sequence clock is due. Once complete and source revision verified,
queue at most one warm command, sharing exactly the upstream static buffer
uploader. The inactive snapshot is independent of active proxy selection,
object descriptors, sorting and view history. The render-command fence
must drain before publication or cancellation completes. A later cache
hit restores all nine static streams and their counts/offsets together.

A failed/disabled warm request leaves the ordinary async import path.
There is no GPU fence or stereo presentation acknowledgement yet:
the command fence orders CPU/render-thread work only. RHI LockBuffer and
uploads may block the render thread; no bandwidth throttling or measured
VR frame-time guarantee. This is not a fully qualified double-buffered
renderer. The CPU cache is still required to retain immutable identity
for revisits; the pending CPU payload remains alive until publication.
CI now attempts the transforms on the exact pinned upstream checkout,
not only synthetic fixtures. Native UE5.9 compilation is deferred.

Design references (concepts only, no code copied):
- Enndee/Splatviewer_VR: neighbor preload and sequence RAM preparation.
- DazaiStudio/SplatRenderer-UEPlugin: temporal stream and direct frame access.
- YuanBaoSMadLab/OpenSplat4D: GPU cluster LOD and compaction.
- eccyan/GSeurat and dewilkinson/splatpak: physical/logical GPU residency,
  bandwidth-limited paging. SplatPak is DX12-specific and not an UE plugin.
- Babylon.js GaussianSplattingStream: keep coarse parent visible until a
  finer representation is resident. A common stereo exact-cover cut is
  still required in this project.


## Experimental GPU upload acknowledgement

The optional next-frame prewarm now supplies a single-request atomic ticket.
The render thread inserts an RHI GPU fence after the static upload (or
after the earlier upload for a cache hit) and polls it when rendering makes
progress. A successful poll acknowledges the ordered GPU work, not the
display of a frame, physical residency or synchronized eye presentation.
Cache rejection/eviction is reported separately. A queued warm request
does not publish while its ticket is pending. After two seconds without
acknowledgement playback stops and retains the previous frame. Rejected
prewarm may use the ordinary submission path, which remains unverified.
Cancellation drains the render command but does not wait on the GPU.
No blocking GPU fence wait, device flush or busy polling is introduced.

Single-GPU Windows/DX12 qualification is required. Native compile and
runtime tests have not been run; a render-thread fence is still used for
command lifetime independently of the GPU fence. Stereo activation and
allocator-level retirement/residency remain separate work.
Reference: Epic FRHIGPUFence::Poll documentation.

## Active asset inspector (experimental)

Opening the library also opens a separate context panel. Directory selection
and active resource are independent: the inspector shows submitted / ready /
failed state, any pending foreground frame, actual .sapp representation,
scale, sequence controls, payload and cache estimates. No sidecar is activated.
Materials/lighting/MetaHuman/SPTEX/DLSS indicate unavailable until connected.
No source files or physics state are modified. Manual playback and frame
selection still use the existing asynchronous / synchronous paths.

Desktop: Tab opens/closes library and inspector; I toggles inspector
independently. VR: B opens/closes the paired menu; A switches joystick focus
between the open panels (A still plays/pauses with menus closed). Right-stick
click executes the focused action. Left-stick click keeps "open current" in
library focus, otherwise toggles inspector. Both panels require neutral stick
after a menu/focus change, and block rig navigation while either is open.
Pointer/slider interaction and actual VR visual layout remain unqualified.

See [AppearanceRenderingPlan.md](AppearanceRenderingPlan.md) for the audited
GBuffer candidates and rendering-only scope. GaussFX and StarLightGS can be
prepared as isolated candidate projects through PrepareRenderer.ps1; they do
not yet implement the packaged external-file viewer interface.
