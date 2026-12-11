# UE5.9 scene plan

## RendererLab
Native game mode ASplatLabGameMode, command line -Splat="D:/captures/scene.ply".
Initial desktop pawn only. Dedicated playable map still needs creation in Unreal Editor.
Add a metric calibration grid, 1 m cube, opaque depth occluder, camera path, neutral exposure and stereo test markers. Keep overlays optional for benchmarking.
Add OpenXR pawn with tracked camera, floor origin, motion controllers and separate desktop fallback. Do not equate OpenXR plugin activation with working VR.

## Splatviewer
Separate production map, neutral environment, file browser, favorites, cache and movie mode. Match current Unity controls after reviewing the parallel Unity branch. Preserve original metric scale; fit is explicit.
Do not commit generated binary maps until created and inspected with UE5.9 Preview.
