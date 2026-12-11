# Sharp2 0.3.0-dev6 — HD refinement and geometry maps

This is a cumulative development release from `Sharp2-v0.3.0-dev5-Surface-HD.zip`. It does not modify the validated isolated Python environment, the injection profiles, or the native scene import safety policy. It is not Sharp2 1.0.

## New stage: Direct GS photometric refinement

The optional isolated stage executes after Direct GS has saved the base PLY and exited. It is disabled by default; single still image and PLY export only. It can also be run on an existing completed Direct GS job with a sealed depth cache. Existing sources and base PLY are never overwritten.

- Colors: optimize degree-zero RGB only, preserving the original opacity and geometry.
- Colors + opacity: first optimize colors, then colors and opacity with a bounded change of +/-0.15 in opacity probability. Positions, rotations, scales, point count and metric calibration remain unchanged, byte-for-byte in the PLY.
- The foreground mask is fixed from finite positive calibrated DP2 depth inside the specified clipping range. Invalid depth is unsupervised, not assumed to be background. Valid depths explicitly clipped are penalized for alpha leakage. A fixed mask prevents simply dropping difficult pixels from the error score.
- Objective: foreground RGB MSE on black-composited render + 0.2 * missing alpha MSE + 0.2 * clipped alpha MSE. Optimization also includes a color anchor and, in the second stage, an opacity anchor. An accepted candidate must improve the objective, not worsen foreground MSE beyond a numerical tolerance, and not reduce mean foreground alpha or the fraction of foreground pixels with alpha >= 0.95 by more than 0.005. Clipped alpha MSE may not increase by more than 0.005. These are pilot thresholds, not a validated visual-quality standard.
- Uses `gsplat.rasterization` 1.5.3 with packed projection and RGB values, centered pinhole intrinsics. No changes to the camera. The full-frame renderer uses the rectified native RGB cache when available; the mask is nearest-resampled from DP2. `Render MP = 0` uses native image resolution; default is 1 MP for the pilot. Full-resolution memory and runtimes have not been verified. No silent downscaling or OOM fallback. Antialiased rendering is optional on CLI; the UI uses classic rendering by default for consistent comparison.
- Each iteration is reported to the existing generation progress. Separate worker process; if it fails, `hd_refinement.json` records failure and the base remains the result. A successful accepted output is selected as the result folder, and Previous result allows switching to the base. No native automatic import is performed.
- Outputs under `refinement/<timestamp-id>/`: `before.png`, `after.png`, `target.png`, `before_alpha.png`, `after_alpha.png`, `foreground.png`, `report.json` and a PLY if accepted. `hd_refinement.json` points to the latest report. Results are per reference view only; they do not prove improved novel views or geometric accuracy.

API checked against https://docs.gsplat.studio/versions/1.5.3/apis/rasterization.html . No CUDA or gsplat available in the development container. The differentiable optimization loop is exercised using a small CPU differentiable stand-in, not the actual rasterizer. The original pilot `refine_direct.py` remains available for comparison. Experimental SHARP split code remains disabled.

## Geometry maps

Optional `MAPS` export in Clipping & Export, for both DP2 methods; disabled for SHARP Native without depth. Generates a compressed NPZ and 5 PNG previews per selected frame: normals (camera +X right, +Y down, +Z forward; normals oriented +Z), depth edges, neighbor support, validity and clipping mask. Normal vectors are float32, invalid values NaN. Support counts consistent neighbors (0–4); it is a geometric heuristic and **not** DP2 uncertainty or learned confidence. Normals use one-sided/central depth derivatives of the perspective unprojection, rejecting discontinuities. The calculation uses row strips, at the cached depth resolution. Maps are diagnostic outputs; they do not yet drive fusion or optimization, and no SAM/Marigold inference is included. May use substantial RAM/disk at 8K or in long video sequences.

## Installation and first test

Close LichtFeld and extract the cumulative archive into `Q:\GS_Tools\Sharp2`. Do not run setup on the validated worker. Then:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "Q:\GS_Tools\Sharp2\validate.ps1"
```

In LichtFeld: Direct GS > Sampling = Surface HD (experimental); HD refinement = Colors or Colors + opacity (pilot); 12 steps per stage; Render MP = 1 for the first run. Select PLY and optionally MAPS. Generate All / Resume. If accepted, Open PLY folder opens the refined result; Previous result switches back to the original. Import manually into a separate empty LichtFeld scene. If gsplat fails, read the worker log and use the explicit probe below; no dependency changes are performed by this release.

Standalone on the existing Direct GS smoke job, with LichtFeld closed:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "Q:\GS_Tools\Sharp2\refine-hd.ps1" -Job "Q:\GS_Tools\Sharp2\validation_reports\20261126-111932\reconstruction\20261126-112039-b4269d68" -Mode coverage -Steps 12 -MaxMP 1
```

The script first runs a genuine gsplat forward/backward CUDA probe. It may compile gsplat locally. It will stop on failure without altering any packages. Try `-MaxMP 0` only after a successful 1 MP run, and compare separately with the base PLY. Native RGB is only used when available in the job cache. Existing smoke test Direct GS may only have a 1 MP cache depending on source; this is not a quality benchmark.

## Validation performed

89 CPU tests including 13 added since dev5, existing CLI reconstruction from a synthetic sealed cache, new map exports, simulated native host contract, candidate export integrity, fixed-mask objective and optimizer loop with CPU stand-in, failure fallback. No real GPU inference, gsplat render, PowerShell execution or native LichtFeld test in this environment. No claim that this is a production release.

## Remaining gates

Actual gsplat 1.5.3 forward/backward on Windows RTX 4090, visual comparison and full-frame 4K/8K VRAM benchmark, geometric map integration into refinement, SAM/Marigold external analysis adapters and license validation, SHARP layer-aware densification and refinement, pose estimation and multiview fusion, temporal tracking and stability, native import crash investigation.
