# Renderer integration decision — provisional

## Baseline
Keep Enndee renderer and IFJA controls on develop/splatviewer-next. No changes to main or UE5. Existing P0 fixes require Unity compilation and fixtures.

## Aras-p 2.0
GaussianSplatData uses persistent NativeArray ownership, position 12 bytes, geometry 12 bytes (packed quaternion, half scale and opacity), color 4 bytes (RGB10E2), degree-dependent SH, four-byte dummy buffer for SH0. Nominal SH0 attributes 28 bytes/splat excluding other GPU resources. Evaluate fidelity versus current Float32 reference. Do not equate quantized storage with lossless SH0 elimination.

## Ninjamode
GaussianSplat3DRenderer.Source exposes IGaussianSplat3DDeformation, SetDeformation and TryGetFrame, plus render-data revision tracking. Evaluate for XR and dynamic source integration. Pin upstream revisions before implementation.

## Interface requirements
Independent CPU decode, GPU upload, render and playback responsibilities. Explicit ownership and disposal. Separate capacity and active count. Track topology, position and attribute revisions. Support independent frame replacement and stable-identity deformation separately. Keep source degree, stored degree and rendered degree distinct. Preserve camera metadata, source coordinate conventions and scale. Never assume index correspondence across independent SHARP frames.

## Next implementation gates
1. Add deterministic PLY/SPZ/SH fixtures and compile baseline.
2. Isolated Aras-p and Ninjamode feasibility prototypes; no replacement of production package until comparison.
3. Shared runtime loader and bounded cache.
4. Persistent frame upload and timeline.
5. Native temporal and deformation experiments.

Compare desktop, PCVR and Quest separately, including reference imagery, stereo stability, GPU p95, RAM/VRAM, seek and controls. UE5 may share fixture specifications but not Unity implementation. No performance results claimed yet.
