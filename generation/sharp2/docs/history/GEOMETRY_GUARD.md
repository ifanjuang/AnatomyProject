# Depth collapse guard and controlled comparison

Based on dev4 Depth Grade Hotfix. This release adds a pre-clipping check on enhanced SHARP camera-space Z, after metric calibration. It rejects outputs if more than 25% of positive finite Gaussian centers are below 10% of the DP2 depth first percentile, or if any center has nonpositive/nonfinite Z. These are conservative diagnostic heuristics, not a proof of geometric accuracy. No automatic global scale correction, pruning, or fallback to a different engine. A rejected job retains its sealed depth cache and does not publish a completed result. Per-frame `geometry_checks/*.json` records the check when valid statistics can be computed. Existing PLYs are not modified.

For the reported still-image job, run (LichtFeld closed):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "Q:\GS_Tools\Sharp2\compare-depth.ps1" -Job "Q:\Inputs\IMG_3555_Sharp2\20261126-140958-79b6d3c3"
```

This runs Direct GS and enhanced Bounded on independent copies of the same sealed depth cache; source fingerprint, focal settings, depth model, optical correction, frame selection and resolution come from the original manifest. It uses the original applied metric scale, disables clipping and experimental refinement, and creates new jobs. Original PLY and cached depth are unchanged. The comparison JSON is written into the original job folder. If the source has changed or cache integrity fails, the engine refuses reuse. The report's frontmost-center proxy is not a rasterized depth image.

67 CPU tests passed in this development environment. The new comparison command construction and synthetic collapse guard are tested; real SHARP/DP2 GPU, PowerShell on Windows and LichtFeld remain untested here. No dependency changes.
