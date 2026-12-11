# Depth grade diagnosis / experimental still-image profile

The previous enhanced method hard-coded `exr_grade`, `polynomial`, `percentile` and `grade_min_slope=1.0`. In the upstream grade implementation the forced slope is applied then the curve is re-anchored by an additive offset. This can drive the near field to the minimum positive-depth floor when the source has a much wider depth range than the reference. This is a plausible explanation for a collapsed foreground, not proof for any specific job. Upstream also documents a separate approximately 3.4x injection scale offset for its checkpoint; this does not explain relative distortion by itself and is not automatically corrected here.

New reconstruction selector: **Auto (bounded for stills)** uses upstream `histogram` with no forced slope for single images; sequences keep the previous polynomial/slope=1 recipe. **Bounded / still image** and **Legacy / anti-popping** can be explicitly selected. This is a comparison profile, not a validated new model. A bounded curve can compress far surfaces; avoid applying it to temporal sequences until assessed. Existing source, focal, calibration and depth cache semantics are unchanged. The profile does not alter depth-cache signatures, so use Resume with the same depth settings. Newly exported animation.json records the actual profile and clipping thresholds. No arbitrary global scale correction or automatic background cropping is introduced.

## Diagnostic

Install this archive over the plugin with LichtFeld closed. No setup or dependency changes. Before generating again, run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "Q:\GS_Tools\Sharp2\diagnose-depth.ps1"
```

This selects the latest completed job with a PLY and cached depth from worker logs; verify the job path printed in the JSON. You can also pass `-Job "Q:\...\job"` explicitly. The report compares calibrated DP2 depth with raw PLY centers, gives percentiles and an approximate frontmost center per image grid cell, and checks for extreme near-field collapse. This is not a full rendered depth comparison; sparse coverage, Gaussian footprints, occlusion and clipping can bias the ratios. All inputs are read-only.

Compare Direct GS and enhanced Bounded against enhanced Legacy using the same cached final depth and focal length. Temporarily set Near/Far=0 and background removal off on diagnostic runs, then import each PLY individually into an empty scene. Do not compare differently clipped results or scene nodes with different transforms. No auto import is enabled.

Sources: https://github.com/gitcapoom/Sharp_Depth_Injection/blob/main/sharp_ext/depth_grade.py and https://github.com/gitcapoom/Sharp_Depth_Injection .

Tests: 63 CPU tests passed, including synthetic collapse, uniform scale offset, profile selection and empty coverage. Actual SHARP / DP2 inference, PowerShell on Windows and native viewport remain to be tested on the user's machine. No guarantee that the profile resolves the specific screenshot.
