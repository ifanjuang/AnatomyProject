# Sharp2 Dev14.23.7G.1D.4 — Subject-only fidelity control

Incremental against 38aba2e (7G.1D.3). Diagnostic direct visible-surface branch. No edits to native SHARP or existing production/Enhanced topology. This release adds a strict subject guard and a rectangular directional ablation; continuous/radial tangent sampling and SHARP hybrid attachment are subsequent work, not implemented here.

## Subject policy

Both `--adaptive` and `--structure` require `--subject-mask`, the exact HD matting `evidence.npz` used by the Sapiens pointmap. Image and context SHA-256, raster shape, pointmap mask hash and input stability are checked. Foreground alpha >= .99 is eligible; alpha <= .01 is confident background; all remaining pixels are protected. These are conservative experimental thresholds, not calibrated model probabilities. If confident foreground or background is absent, fail closed. For multiple people, isolate the intended subject in the mask before building the pointmap. Do not silently use all foreground as the selected person.

All candidate cells and parent/child footprints must lie in the trusted core. The guard projects full 3D covariance into the source camera and uses an enclosing circle of 3.5 sigma plus raster covariance floor and pixel margin; it is conservative but Gaussian tails have infinite mathematical support. Retained rows are unchanged. Compare at identical source raster, camera and orbit pivot: reject if any protected pixel changes by more than one 8-bit RGB/alpha code. Source RGB error is evaluated on the confident subject only; regional RGB and full-frame coverage guards apply to both refinement branches. No candidate becomes production geometry. Downsampled previews cannot pass the full-resolution gate. For real native SHARP associations, source footprint alone is insufficient: require depth, visibility, role and provenance before permitting edits. The sealed SHARP reference is never edited by these commands.

`structure_direct.py` compares 2x1, 1x2 and 2x2 child proposals over all pixels of the cell, with separate RGB and signed tangent residual scores. Candidate parents are replaced only if every child passes the size and subject checks. Rectangular axes are a comparison baseline, not rotation-invariant radial placement. Opacity retry only touches newly created rows; it must pass the same gates. No background insertion, pruning or opacity change.

`native_photo_reference.py` is an independent optional subject-only PLY at the native rectified RGB grid. It copies actual RGB pixels, interpolates only supported inverse-depth samples and verifies provenance; it does not invent HD geometry or guarantee a pixel-exact composited render. No background in this independent reference; it is not a full-scene replacement. Full resolution can consume substantial RAM/VRAM; explicit point budget required, and no automatic budget overflow/downsampling.

## Windows qualification

Use the existing `$worker`, `$ctx`, `$root` and generated pointmap from README-7G1D.md. The mask must be the same artifact used by the pointmap exporter. Check visually before using it. Start at ~1 MP; for 4 MP context use `--max-render-pixels 4000000` if memory allows. No model installation here.

```powershell
cd Q:\GS_Tools\Sharp2
$worker = "$PWD\.sharp2-worker-py313\Scripts\python.exe"
& $worker -m pytest -q test_subject_density_guard.py test_structure_direct.py test_adaptive_direct.py test_native_photo_reference.py
& $worker .\demo_subject_density.py "$PWD\validation_reports\subject-demo-$(Get-Date -Format yyyyMMdd-HHmmss)"
& $worker .\qualify_direct_anatomy.py $ctx "$root\pointmap.npz" `
    --subject-mask "$root\mask\evidence.npz" `
    --output "$root\subject-fidelity-$(Get-Date -Format yyyyMMdd-HHmmss)" `
    --stride 4 --adaptive --structure --native-sharp --device cuda --render --max-render-pixels 4000000
```

Optional separate native RGB surface (explicit budget, adjust only after memory review):

```powershell
& $worker .\native_photo_reference.py $ctx "$root\pointmap.npz" `
    --subject-mask "$root\mask\evidence.npz" `
    --output "$root\native-photo-$(Get-Date -Format yyyyMMdd-HHmmss)" `
    --max-points 8000000 --device cuda
```

Inspect `quality_comparison.preferred_diagnostic` and `subject_background` within report.json, all RGB/gray/alpha views, and the subject-demo figure. Add `--maps`/`--normals` for aligned variants per prior README. Synthetic tests only; CUDA, portraits and oblique-view compositing with actual SHARP remain unqualified. The separate native SHARP render is an ablation, not a merge.
