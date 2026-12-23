# Sharp2 — 9E geometry qualification and handoff (2026-12-11)

**Historical qualification status: experimental, not production-ready.** See [current 9E closure ledger](9E_CLOSURE.md) and [revised roadmap](../ROADMAP.md). Experimental 9F development may consume sealed independent native candidates; `F_ready` remains false for qualified geometry promotion. This handoff records the Windows qualification, the selected direction and exact diagnostic launchers. It does not activate a new production geometry path. Do not change the old StableSplat, Unity or Splatviewer repositories; the active UE code will be integrated here.

## Starting point and provenance

- Stable source archive: `500b62d4b60699a343d1e00bb26a2fa5428ffc13` (Windows finalization). Closure report: 1007 passed, 5 skipped, zero failures; synthetic four-mode binding passed; real binding blocked. This is the baseline result, not a fresh full-suite result after later patches.
- Apply/retain the previous 9E increments in order: real-binding, camera-lock, native-audit, opacity-encoding, evidence-batch. See `../generation/sharp2/docs/history/README-7G1D9E-REAL-PILOT.md`, `../generation/sharp2/docs/history/README-7G1D9E-EVIDENCE-BATCH.md` and `../generation/sharp2/docs/history/README-7G1D9E-MULTIFACE.md`. The local working branch was `feat/9e-real-qualification`; actual local HEAD and remote must be checked before merging.
- Keep existing legacy worker: Windows, RTX 4090, Python 3.13, Torch 2.7.1+cu128, torchvision 0.22.1+cu128, gsplat 1.5.3, CUDA 12.8; Transformers 5.24.1 for SAPIENS. Do not upgrade or recreate the worker during this qualification.
- Five pilot photographs without reliable physical camera metadata, with different framing, accessories, poses and occlusion. Do not infer identity or fuse different subjects. Original images, PLY, NPZ, personal paths and raw reports stay outside Git. `9E_GEOMETRY_EVIDENCE.json` contains aggregate, anonymized numeric diagnostics and hashes of the original reports.

## Findings and decisions

1. SHARP native (A0) and uniform scale (A1) are appearance baselines; preserve their original means, covariance, opacity, colors and layers. Existing nonlinear grade A2 visibly stretches heads, arms, clothing and hats in some cases. Keep A2 as a comparator, not a default correction for humans.
2. SAPIENS2 1B and 5B BF16 inference succeeded on the five new pilots. 5B weights ~9.96 GiB and measured peak allocated ~13.07 GiB. Both use 1024x768 native inference, with HD postprocessing rather than independent HD observations. Camera rejection is distinct from inference failure. Translation-only compatibility: 1B 0/5, 5B 2/5. The 5B implicit-camera diagnostic fits the predicted XYZ much better than the DP2 reference, but this is not physical calibration. The 1B/5B differ by region; 5B does not win every case.
3. Pilot 01, 5B FP32: B0 raw/B1 translated surfaces visibly smoother than the earlier BF16 previews, preserving a plausible profile and main garment folds. Numerical quantization is a plausible contributor; the change of renderer means this is not a controlled proof of causality. FP16 and 1B FP32 remain to be qualified on identical renders. The FP32 report shows B2 ray reprojection changes 92.722% of 562849 sampled neighboring edge lengths beyond the symmetric 10% criterion; median absolute log ratio 0.5800, P95 1.3091. This is a local distortion diagnostic, not an anatomical error measurement. B2 also shows striations. Keep B2 diagnostic only.
4. DP2 Large is a complementary detail source, not a universal geometric target. Do not mistake agreement between estimators for metric truth. Both SHARP and pointmaps can omit occluded areas; a monocular front surface cannot establish full anatomy.
5. The V3.2 orthographic comparator uses a common robust DP2 foreground frame, common orbit and angle-independent scale, with a robust depth fence and 0.5/99.5 percentiles for framing only. The earlier JSON numpy scalar error and oversized frame were fixed. A0/A1 use equivalent display units; B0/B1 preserve raw shape up to documented display registration. SHARP gray is unlit constant, surfels gray use geometric shading; independent valid surfel supports currently differ. Common rows are for metrics only. Do not interpret differences in shading or coverage as pure geometry differences. Subject-only SHARP preview and identical common-support surface render are next.
6. Axes identity is a diagnostic hypothesis, not an independently reviewed convention. Physical camera, metric scale, independently observed anatomy, canonical binding and 9F readiness remain unvalidated. Keep flags `metric_validated`, `independent_view_validated`, `geometry_published`, `F_ready` false.

## Reproduction — Windows

The archived diagnostic scripts are in `tools/9e/`. Use `--repo` to point to the current checked-out Sharp2 root; the scripts import the existing repository modules. No production module was changed by this handoff. Previous external copies under GS_Tools need not be deleted. Reports are immutable: each invocation must use a new output directory outside inputs. Reuse existing sealed results rather than rerunning.

```powershell
# From the AnatomyProject repository root; the existing local Sharp2 worker may also be reused.
$monorepo = (Get-Location).Path
cd (Join-Path $monorepo 'generation\sharp2')
$env:SHARP2_WORKER_PROFILE = 'legacy'
. .\worker-env.ps1
. .\cuda-env.ps1
$worker = $Sharp2Python
$repo = (Get-Location).Path
$tools = Join-Path $monorepo 'tools\9e'
# Set $suite to your existing qualification directory; keep it outside Git.
$mask = "$suite\mask\batch-report.json"
$dp2 = "$suite\dp2\batch-report.json"
$rev5 = '75ccdf5a89f5d7e75c498dfd08c4b333a56a11ec'
$rev1 = '54215eb82a4d9cbeabdc5c2c2e1b09086212e6f1'
$stamp = Get-Date -Format yyyyMMdd-HHmmss-fff
$point = "$suite\pointmap-5b-fp32-$stamp"
# Inspect existing reports and choose only unfinished cases. No --case means all cases in mask report.
# Full 5B FP32 requires accelerate and 32 GiB initially free RAM in this offload implementation.
& $worker -c 'import accelerate; print(accelerate.__version__)'
if ($LASTEXITCODE -ne 0) { throw 'Existing accelerate unavailable; do not upgrade automatically' }
& $worker -u "$tools\Sharp2-9E-pointmap-precision-v2.py" --repo $repo --mask-report $mask --model facebook/sapiens2-pointmap-5b --revision $rev5 --precision fp32 --cpu-offload --axes '[[1,0,0],[0,1,0],[0,0,1]]' --output $point
if ($LASTEXITCODE -ne 0) { throw 'Pointmap inference failed' }
$align = "$suite\alignment-5b-fp32-$stamp"
& $worker -u "$tools\Sharp2-9E-pointmap-align.py" --repo $repo --point-report "$point\batch-report.json" --dp2-report $dp2 --output $align
if ($LASTEXITCODE -ne 0) { throw 'Alignment failed' }
& $worker -u "$tools\Sharp2-9E-visual-ortho.py" --repo $repo --point-report "$point\batch-report.json" --dp2-report $dp2 --alignment-report "$align\alignment-report.json" --max-pixels 1500000 --max-samples 1500000 --wide --output "$suite\ortho-v32-5b-fp32-$stamp"
if ($LASTEXITCODE -ne 0) { throw 'Orthographic diagnostic failed' }
```

For 1B FP32 use `$rev1`, model `facebook/sapiens2-pointmap-1b`, `--precision fp32` without offload; for 5B FP16 use `$rev5`, `--precision fp16` without offload. Use distinct output directories. For previous BF16 or FP32 results, skip inference and set `$point` to the existing pointmap directory; reuse an existing valid alignment report when available. Model revisions are pinned from actual pilot reports. No automatic fallback. For 5B FP32 CPU offload performance, retain the runtime JSON; the visual report alone does not establish exact memory/time usage. The 5B BF16 memory measurements must not be extrapolated as measured FP32 results.

## Next implementation sequence — do not skip gates

### T1 — controlled precision / renderer audit
- Repeat FP32 on remaining four pilot cases; reuse masks and DP2. Compare 1B/5B BF16, FP16, FP32, same model checkpoint, same RGB, mask, raw resolution, camera and support. Disable TF32 for full FP32. Keep raw output and scale dtype logged, export postprocess FP32, no hidden fallback. Test mixed precision (BF16 backbone, FP32 decoder/XYZ and scale heads) only if full FP32 reference confirms benefit; inspect actual model architecture first.
- Same pixel/3D support, same surfel footprint and shading; separate full scene versus isolated subject, perspective source-camera fidelity versus fixed orthographic morphology (0, ±30, ±60, ±90 degrees; add elevation later). Record coverage, normal angle distributions, tangent-plane residual normalized by spacing, multiscale edge/curvature statistics. Separate occlusion/coverage holes from geometry errors and renderer sampling holes. No fill or smooth yet.

### T2 — camera hypotheses without shape change
- Recheck pixel centers, resize/crop/padding mapping and axes against official model code; verify focal convention and scale divisor applied exactly once. Preserve physical camera when reliable, and uncertain EXIF/DP2 separately as hypotheses. Do not fit through composites with noncentral projection.
- Compare raw implicit K; known K plus translation; known K plus rigid rotation/translation (robust PnP with positive depth, spatial holdout); constrained camera hypotheses (bounded fx/fy, principal point, and known resize mapping); then global similarity for scale in a common 3D frame. Uniform scaling about camera origin alone cannot improve perspective reprojection. Do not simultaneously optimize unidentifiable scale/translation or claim true metric size without independent constraint.
- Existing gate median <=0.005 image diagonal and P95 <=0.02 diagonal on holdout, positive depth, minimum support. Report each candidate and its degrees of freedom; use separate validation tiles and region breakdown. A good fit to predicted XYZ proves internal camera consistency only. If incompatible, keep native geometry and reject rather than force reprojection. A new accepted experimental K requires re-running SHARP with that K as a separate comparator; never silently replace the stored K.

### T3 — normals and multiresolution
- Review SAPIENS normals 1B/5B revisions, axes, sign and scale. Compare direct normals, robust local PCA normals and perspective depth normals; signed angular tests and separate edge masks. No automatic identity axes. Reuse existing `normal_input.py`, `anatomy_normal_fusion.py`, `hd_evidence.py`, `cross_source.py`, `surface_evidence.py` and 7G integration where appropriate.
- Test head/face and body crop predictions independently with recorded crop intrinsics, overlapping pixels and rigid/similarity registration. Keep global pointmap anchor; blend only mutually consistent regions. A crop can alter prior and scale. Test DP2 Large versus MoGe-3 only after checkpoint/runtime compatibility and source code review; no claim that MoGe-3 is already integrated.

### T4 — surface fusion and constrained deformation
- Anchor low-frequency geometry on best qualified SAPIENS candidate. Medium/high-frequency residuals from DP2/MoGe/normals only where consistent and observed. Work on same surface and coordinates; local tangent or normal displacement with confidence, robust loss and discontinuity-aware graph. Avoid smoothing across semantic/occlusion boundaries. Preserve face proportions and garment layer separations. Separate noise, true geometry and texture. Evaluate normal integration against existing 7G solve and discontinuity-aware integration/BiNI before adding a solver.
- Rigid first; local ARAP/embedded deformation only for identified, bounded residuals. Use heldout reprojection, local singular values/determinant, foldover, length/area ratios, depth order, curvature, and independent-view error when available. Regional reject/rollback; no unconditional ARAP after a failed camera gate. No production changes until validated.

### T5 — transport and real anatomical binding
- Reuse `canonical_transport.py`, `hybrid_transport.py`, `covariance_transport.py`, `guarded_transport.py`, `qualify_canonical_binding.py`, `prepare_9e_binding.py`. Compare ray, tangent and hybrid multi-layer/multiface transport. Keep local offsets and appearance; transport means and covariance by J Sigma J^T (sigma points for bounded nonlinearity), control thickness, positivity, crossings, UV/semantic seams and rejected source rows. Do not snap all splats to one surface.
- RealDenseFace/Pixel3DMM face, MHR/SAM3D Body body: review separate runtime/assets and canonical topology/UV mapping. Do not use face/body priors as independent evidence of unseen geometry. Segmentation generic LABEL_0..28 requires reviewed namespace mapping. Qualify actual binding with independent observations and 4-mode comparisons (legacy, strict, planar multiface, bounded curved multiface). Preserve rejects. Run Windows full tests, write real closure report, merge only after passing gates.
- Revised official sequence: 9F HD fidelity and Surface Analysis; 9G personalized canonical anatomy; 9H UV0/UV1/UV2 HD atlas/UDIM before 9I multi-photo fusion; 9J unseen surfaces/materials; 9K adaptive GS; 9L seam blending; 9M VR/UE5. Distinguish observed, inferred and generated regions. See the closure ledger for outstanding 9E gates; this historical test plan is not a claim that they passed.

## References to review before developing

Official model cards: https://huggingface.co/facebook/sapiens2-pointmap-5b ; https://huggingface.co/facebook/sapiens2-pointmap-1b ; https://huggingface.co/facebook/sapiens2-normal-5b . Existing methods to evaluate: https://github.com/microsoft/MoGe ; https://github.com/facebookresearch/surface_normal_integration ; https://github.com/xucao-42/bilateral_normal_integration ; https://github.com/waczjoan/gaussian-mesh-splatting . These are research leads, not validated Sharp2 integrations. Use pinned source revisions and audit licenses before reuse.
