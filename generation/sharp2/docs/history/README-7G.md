# Sharp2 Dev14.23.7G — local qualification candidate

The published geometry remains unchanged by the regional experiment. No engine install or dependency upgrade is required for the DP2/SHARP path. The current native raster remains limited to 1.1 MP; only the virtual-view raster can reach 8 MP. The graph mode is not a continuous covariance Jacobian and its acceptance is not metric validation.

## Windows qualification

Run in the existing Sharp2 folder, using the existing worker. Each original file is checked separately, its identity and effective focal recorded. Crops without EXIF use the DP2 estimate unless a manual focal is supplied; this does not recover the original optical center. If a crop has metadata, an explicit focal is required rather than trusting possibly stale metadata. The third composite is not guaranteed to be a single pinhole scene.

```powershell
.\qualify-7g.ps1 -CompareLegacy -PerspectiveMaxPixels 1000000 -PerspectiveDetailPixels 3000000
```

This reconstructs each original once (SHARP/DP2), then compares hybrid transport (including 7F's local retry) against the new graph fallback on the same sealed reference. It is not a comparison of independent ground truth. Reports are written to `validation_reports/7g-*`. `diagnostic_complete` does not mean accepted geometry. Perspective audit is skipped on rollback. CUDA compilation preflight uses the existing `cuda-env.ps1`. The per-view detail budget describes the virtual full-frame sampling density, with at most two crops of at most 1 MP each. No increase in model observation resolution is implied.

Reuse an existing job:

```powershell
.\replay-native.ps1 -Job $job -Regional -Coherent -PerspectiveAudit -PerspectivePreset vr -PerspectiveMaxPixels 1000000 -PerspectiveDetailPixels 3000000 -PerspectiveAttribution
```

Use a JSON manifest copied from `QUALIFY_7G_CASES.example.json` for manual focal (`focal`, `focal_unit`, optional `sensor_width_mm`), existing job (`job`), an aligned PNG `subject_mask`, or external source arrays (`sapiens`, `moge`). Every source array must have been generated against the exact cached RGB PNG and its effective camera, not the original JPEG or screenshot. Use `sapiens_hf_export.py` with explicit checked model revision, XYZ convention and foreground mask; use `moge3_export.py` in the separately installed MoGe environment with the pinned clean source checkout and SHA-256-verified checkpoint. The default launcher does NOT run either external network or synthesize missing maps. The SAPIENS pointmap exporter does not infer a separate normal head. Existing bundles with aligned normals may be consumed. No automatic download or install is performed.

## Evidence and transport

- Raw external agreement and conflict screening precede the experimental anatomy weighting. SAPIENS2 receives twice the coarse residual weight and a 0.15 fine-residual gain. The 64 graph diffusion steps are a local pixel-scale approximation, not an anatomical scale calibration. DP2 is the reference of the relative alignment; a model vote is not independent truth. Missing data are not votes. Preserve native relief using existing gates. External observations do not bypass the local admission limits. Normal conflicts are excluded rather than averaged.
- The first hybrid trial is unchanged in the coherent path. If rejected, the graph projects each signed log correction with fixed protected neighbors as zero anchors and no propagation across unverified edges. The bound is 0.008 times native chord length divided by camera distance. Newly rejected rows are anchored and the field is recomputed. Row similarity preserves local ellipsoid shape up to scale, not a full Jacobian; no Jacobian certification is reported for this branch. The conservative bound may leave too little motion to pass the depth gain gate; in that case the existing 7F retry candidates are preserved, with every attempt logged.
- The relief report records associations of suspect edges/stencils with transport status, including moved/static transitions and sigma points. These are associations, not proof of causation. The graph remains same-layer native-grid adjacency, not a full geodesic mesh or robust principal-curvature fit.
- Perspective loss is attributed via the actual linear raster contributions, not nearest centers. The crop has the same camera rays as the full detail grid. A loss of coverage is not proof of a crack, and occluded/inferred surfaces remain uncertain. VRAM preflight is heuristic, not a guarantee against OOM.
- No automatic repair, densification, or regional PLY export. No independent measurement is provided by multiple monocular models.

## Qualification boundary

The supplied photos' original bytes and Q: drive are not available in the development container. The visual examples inform the protocol, but the Windows jobs and external model inference must run on the user's machine. No GPU or PowerShell execution is claimed here. The full suite is separate from the targeted test qualification.
