# Sharp2 Dev14.23.7G.1D.6 — screened geometry and photographic UV

Incremental against aa43ac2. No external code imported, no changes to SHARP,
UE5, PLY schema, CUDA workers or model installations. Diagnostic experiment.

`anatomy_normal_fusion.integrate` anchors on the visible Sapiens surface
(uniform relative scale to DP2 only after spatial agreement). Reuses the
subject-relative DP2 band from `anatomy_detail`, the existing local admission
and `robust_fusion.solve` (screened log-Z, multigrid PCG and Huber IRLS).
Only alpha >= .99 inside the subject is eligible; cut both depth graphs at
jumps, require local normal corroboration and a full supporting stencil.
RGB does not enter the solve. Default axial movement cap is 0.003 of robust
projected subject span times median depth, **not a metric facial tolerance**.
The normal screening scale is 0.08 times subject normalized image-plane
span. These are conservative starting settings, not validated portrait optima.
Post-solve clipping and local pruning recheck all affected normal stencils.
If convergence, support or positive normal gain fails, return Sapiens baseline
(at admitted uniform scale). This is not a proof of anatomical fidelity,
low-frequency morphology preservation, integrability of the input normals or
metric accuracy. No changes to native SHARP background.

The optional `--dp2` argument to `qualify_photo_uv.py` requires aligned normals.
Checks context, image, camera, depth representation and focal provenance,
then builds the visible subject PLY and UV mappings from the candidate or
fallback surface. Texture bytes remain unchanged. The report nests the fusion
qualification. Run the existing Sapiens-only export separately as control.
Both are diagnostic exports, not a full mixed scene. No modified shader is
included. Windows GPU and real images are not tested here.

## Windows qualification

Use the existing `$worker`, `$ctx`, `$root` and exact HD outputs from
README-7G1D.md. Keep the 7G.1D.5 export as control.

```powershell
& $worker -m pytest -q test_anatomy_normal_fusion.py test_photo_uv.py
& $worker .\qualify_photo_uv.py $ctx "$root\pointmap.npz" `
    --subject-mask "$root\mask\evidence.npz" `
    --normals "$root\normals\evidence.npz" `
    --dp2 "$root\dp2-l\evidence.npz" `
    --output "$root\photo-uv-fusion-$(Get-Date -Format yyyyMMdd-HHmmss)" `
    --stride 4 --device cuda
```

Do not treat `diagnostic_complete` as an accepted geometric improvement:
inspect `geometry_fusion.status`, `reason`, `changed_pixels` and the relative
scale report. Omit `--dp2` for the unfused control. Inspect matching views.
The PLY fallback is still flat SH0; continuous textures require the reference
CPU rasterizer or a future textured GPU renderer. No remote commits.

## UE5 handoff requirements

Keep PLY fallback. Versioned binary sidecar must match PLY row IDs and scene
transform, carry per-primitive type, center, oriented tangent frame and
projective mapping or source position, photo intrinsics, texture support and
visibility. Upload image (sRGB), depth and signed normal data (linear) as GPU
resources; support/mip filters must avoid background bleeding. Use actual
ray/plane intersections and unified per-eye alpha/depth compositing with
SHARP primitives. Never concatenate two full surfaces without controlled
replacement. Preserve unlit photo mode; residual normals only affect shading
in a separate mode. Validate source/oblique views and stereo, and benchmark
against existing renderer. MHR canonical UV mapping and deformation later.
