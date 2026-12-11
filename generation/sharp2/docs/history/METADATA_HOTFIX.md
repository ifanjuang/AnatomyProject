# dev6 — automatic camera metadata

- Source selection and navigation start the existing isolated CPU preview worker. The preview response now fills the focal field in Auto (px) mode and reports whether a usable focal was found.
- EXIF camera, lens, physical focal, equivalent focal and aperture are displayed when present. The physical focal is never treated as a 35mm-equivalent focal. Existing focal-plane resolution / equivalent focal calculation is unchanged.
- Camera & optics → Use metadata restores Auto (px). Change the unit to px, mm (35mm eq.) or FOV to override manually. A refresh preserves a manual value; selection of a new source starts in Auto. Restoring a saved configuration preserves its manual focal.
- If the effective focal changes, existing calibration is invalidated as before, while the previous GS remains visible. No inference is launched automatically. Missing metadata leaves the automatic field blank; DP2 can estimate the focal, while SHARP Native remains disabled until that focal is explicitly locked or a valid manual/metadata focal is supplied.
- No automatic distortion correction is inferred from EXIF. Video focal metadata is not newly supported. Existing sequence/batch behavior is unchanged.
- Tests: see TEST_RESULTS_METADATA.txt (97 CPU tests). Includes real synthetic JPEG nested EXIF, upright preview, missing focal, simulated RML bindings, manual override and restored settings. No real LichtFeld or GPU run performed here. The original portrait_b_full.jpg is not available in this environment.
- Install with LichtFeld closed. No setup or dependency changes. Previous geometry/HD/benchmark features preserved.
