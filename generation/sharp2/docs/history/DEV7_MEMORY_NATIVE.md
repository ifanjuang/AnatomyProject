# Sharp2 0.3.0-dev7 — memory safety and native detail pilot

Base: exact `Sharp2-dev6-stability-hotfix.zip`, extracted and tested before changes (98 passing CPU tests). This archive is cumulative. No dependency updates, no upstream repository modifications. Keep the existing `.sharp2-worker` and do not rerun setup.

## Findings from the supplied machine logs
- DP2 native job reserved 31.60 GiB and allocated 27.94 GiB; its SHARP worker and export completed. Host completion log lacks the corresponding generation completion. Memory pressure is credible, but the native crash cause is not established.
- DP2 L at 4 MP on portrait_b_full completed; reserved 10.72 GiB. Bounded injection passed the gross-collapse guard. This is not a full metric or visual quality validation.
- Earlier Surface HD report contained 58.89 mm maximum scale vs 0.668 mm Adaptive. Extreme tangent gradients can create elongated splats. Dev7 bounds the singular values at four times the local projected standard-deviation footprint (heuristic; not a hard spatial mask).

## Actual changes
- `gpu_budget.py`: use actual free/total CUDA memory at worker start; reserve the greater of 2 GiB and 15% total; set PyTorch's per-process caching allocator fraction. This does not cap all external allocations or guarantee host safety. DP2 admission is an explicitly heuristic model-dependent envelope: L uses 7.5 + 1.15*MP GiB, S/B/H estimates uncalibrated; fp32 multiplies estimate by 1.5. For still images admission occurs before model loading. For sequences it is checked before inference but temporal window overhead is not modeled. No silent reduction, no driver changes. `gpu_budget_<phase>.json` and `gpu_admission.json` record the result. SHARP and optional gsplat refinement also use the allocator ceiling.
- `native_detail.py`: interpolate analysis depth to native RGB grid by bounded row strips. Nearest depth sample determines surface membership and validity; spatial/color weights blend only same-surface valid neighbors. This is not new DP2 inference or measured high-res depth. At a depth discontinuity its position remains limited by the low-resolution anchor. Use native RGB for adaptive sample selection and colors, then bounded Surface HD footprints. Optional mode only, single still, <=32 MP and <=5M points; default unchanged. The original cached depth and map exports stay at analysis resolution; `animation.json` separately reports `splat_grid` and its camera focal. The existing scalar centered-pinhole model scales focal by width ratio, with aspect-ratio check. No real full-resolution neural or SHARP densification introduced.
- UI hides Reset to EXIF when Auto is already active. The button restores auto metadata only after a manual override. Native detail mode only for stills; switches back to Surface HD for other sources/batch. Memory rejection exposed in status.
- Previous safe-export guard and retained preview preserved. No new native scene mutation added.

## How to test on Windows
Close LichtFeld and extract over Q:\GS_Tools\Sharp2. Run validate.ps1. Then reuse portrait_b_full's existing 4 MP cache:

```powershell
& "Q:\GS_Tools\Sharp2\run.ps1" "Q:\Inputs\SubjectB\portrait_b_full.jpg" --quality direct --model l --max-mp 4 --focal 0 --formats PLY --sampling surface-native --point-budget 2500000 --resume-depth "Q:\Inputs\SubjectB\portrait_b_full_Sharp2\20261126-164308-54fbcc01"
```

Compare against the same command with `--sampling surface` instead. Neither modifies the depth cache or the existing job. If the cache signature differs, omit `--resume-depth` to recompute at 4 MP. Use an empty scene and manual PLY import until native crash is diagnosed. Next run the same 4 MP SHARP + DP2 settings from within LichtFeld. Collect Windows crash events if it closes. Do not select full native DP2 L by default; 8 MP can be attempted if the memory preflight admits it, after successful 4 MP test.

## Tests and limitations
See `TEST_RESULTS_DEV7.txt` and `NATIVE_SYNTHETIC_REPORT.json`. The latter runs 1632 x 2449 synthetic depth -> 4160 x 6240 with 2.5M budget, verifies no intermediate depths across a sharp two-plane discontinuity and valid output arrays. It is not a GPU, Windows, NAS or LichtFeld test. The actual photo is not available in this environment. Further work: full-res tiled photometric optimization, SHARP layer-aware densification, external SAM/Marigold, Lensfun profile identification + safe geometry correction, multiview and temporal. GPU validation and licensing still required. Do not call this 1.0 or a crash fix confirmed on the host.
