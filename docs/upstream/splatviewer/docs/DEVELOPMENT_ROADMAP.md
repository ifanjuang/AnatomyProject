# Splatviewer VR — development roadmap

Status: source audit; no Unity compilation or device benchmark yet.
Base: develop/splatviewer-next, Enndee merge 442823f94ef5a5ec06b140962f0797785eccb84b.
Keep main stable. Preserve IFJA controls, scenes, XR settings, file browser, favorites, desktop fallback, file associations and direct runtime loading.

## P0 — correctness
- PLY: parse declared property types and SH degrees 0–3; validate lengths, finite values and counts. Test SHARP metadata and mixed property layouts.
- SPZ: current reader incorrectly treats v3 rotations as three bytes. Reject unsupported layouts until verified; evaluate Aras-p 2.0 SPZFileReader, ZstdDecoder and prepare job against Niantic reference fixtures (v1–v4).
- Coordinate conventions: explicit source-to-Unity basis, covariance and SH transform. For X reflection in current SH basis negate coefficients 3,4,7,10,13,15 (DC indexed zero). Do not apply a universal mirror without format fixtures.
- Sort invalidation: new asset, frame, position revision, model transform; test Once and OnTransformChange. Audit stereo per-eye projection and XR render modes.
- SPX/SOG: reject missing required blocks, invalid palette labels and truncated payloads; compare with reference decoders.

## P1 — runtime core
Shared decoder/preparation library for both projects; keep platform controls separate. Explicit ownership, bounded queues, cancellation and memory budget based on available resources. Avoid main-thread synchronous retry. Preserve source palettes where possible; SH0 must not allocate 192 bytes per splat. Retain lossless reference mode. Cache prepared data on disk only with versioned source identity and atomic writes. Preserve SHARP camera metadata when present.

## P2 — movie
Keep current RAM preload option. Add bounded streaming with independent frame support, persistent GPU capacity, active count distinct from capacity, synchronization before reuse, and timeline controls. No index correspondence assumed for independent Sharp2 frames. VAST keyframe/delta codec is a separate optional experiment.

## P3 — renderer comparison (parallel spike before committing to P2 GPU interface)
- Aras-p 2.0: runtime loading, native jobs, SPZ, camera metadata.
- Ninjamode 0.4: per-camera and per-eye state, sort revisions, culling, 2DGS and neural 4DGS. Unity 6000.3 minimum.
- ITHACA 0.1: temporal splats, runtime loader, segment junctions. Unity 6000.0.77f1 declared.
- VAST master: indexed SPZ v4 keyframes and Zstd deltas, persistent native buffers, seek.
Do not wholesale merge engines. Pin upstream revisions before importing code; preserve license notices and audit dependencies. Prototype separately; select backend after tests. Multiple renderers need correct cross-model transparency ordering.

## Acceptance gates
Fixtures: asymmetric orientation and SH, PLY SH0/1/2/3, SPZ versions, SOG/SPX palettes, malformed files, SHARP, LichtFeld, 1–10M static scenes, 300/1800 independent frames, temporal actor plus static scene. Compare reference images and per-eye views; record CPU/GPU p50/p95/p99, dropped frames, RAM/VRAM, load latency, seek, cancellation, 30–60 minute endurance. Test Windows desktop, PCVR and Quest separately. No release without compilation and control regression checks.

## References
https://github.com/aras-p/UnityGaussianSplatting
https://github.com/ninjamode/Unity-VR-Gaussian-Splatting
https://github.com/frenchtouchXR/ithaca-4dgs-unity
https://github.com/VAST-Lab/vast-volumetricvideo-renderer
https://github.com/nianticlabs/spz
https://github.com/playcanvas/splat-transform

All performance improvements remain hypotheses until measured. Public MIT repository status does not establish licensing of every dependency or model.
