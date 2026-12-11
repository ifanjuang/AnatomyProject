# Reference photograph benchmark

Reference: `Q:\Inputs\SubjectB\portrait_b_full.jpg` (user-supplied 4160 × 6240, Fujinon XF35mmF2 R WR). The original JPEG was not available in the development container. The script reads metadata on the user's machine, uses a common native pixel focal length, and does not alter the JPEG or the installed worker. The physical 35 mm focal is not the 35 mm-format equivalent; the manufacturer's equivalent is 53 mm (https://www.fujifilm-x.com/fr-fr/products/lenses/xf35mmf2-r-wr/specifications/). Use the equivalent only as a fallback if EXIF focal-plane or equivalent metadata is unavailable. JPEG distortion is assumed already corrected for the benchmark; no extra correction, calibration, or clipping is applied.

First run, with LichtFeld closed:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "Q:\GS_Tools\Sharp2\benchmark-photo.ps1" -EquivalentMM 53 -Refine
```

Defaults: DP2 L, maximum 4 MP processing, 2.5 million Direct GS budget, 1 MP refinement render. Adaptive, Surface HD and Bounded reuse the same sealed depth cache. Native SHARP uses the same supplied focal, without a DP2 cache. The optional gsplat forward/backward probe precedes refinement (may compile CUDA extensions). It does not install any package. The optional 12 + 12 step color/opacity refinement retains base geometry and accepts only improved fixed-mask scores. Logs and benchmark.json are stored beside the source in portrait_b_full_Sharp2_benchmark/<run-id>.

Full resolution test after first run passes:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "Q:\GS_Tools\Sharp2\benchmark-photo.ps1" -EquivalentMM 53 -MaxMP 0 -Budget 5000000 -Refine -RenderMP 0
```

Full-frame inference/refinement on this 26 MP source is unvalidated; RAM, disk and VRAM use can be substantial. A failed stage is logged; no automatic reduction in resolution or modification of dependencies. Use smaller limits if required. Neither the PLY audit nor the proxy depth comparison establishes absolute metric accuracy or visual quality. SHARP's internal inference remains 1536-square, and Direct GS point budget does not equal source pixel count.

92 CPU tests passed, including three benchmark configuration tests. No Windows, GPU or real JPEG benchmark executed here.
