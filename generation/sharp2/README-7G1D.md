# Sharp2 Dev14.23.7G.1D — native HD evidence

Incremental patch against 7G.1C (`f2ac718`). No SHARP, PLY, CUDA profile, environment or production pipeline changes. This is diagnostic only.

## Review and fixes

The first SAPIENS ablation now excludes embedded normals, and `sapiens_unscaled` preserves the prepared anatomy before relative scaling. The normal gate now removes edits touching failed stencils, then rechecks all affected stencils up to eight pruning passes. Whole-candidate rollback remains the fail-safe. Compatibility is not ground truth. Weighted high-pass filtering does not guarantee all low-frequency modes are unchanged; graph diffusion scale is in grid pixels, not millimetres. No automatic adjustment of model axes or anatomy.

`hd_context.py` prepares RGB from the original upright/rectified image in the sealed job cache (usually `000000.native.png`). It verifies seal membership, hashes, camera and exact Lanczos reproduction of the existing processed RGB. It refuses incompatible inputs rather than upsampling the 1 MP cache. It records the exact raster transform and effective centered scalar K (maximum 0.2% vertical focal discrepancy). If the original cache used a different resize implementation, an equality failure is diagnostic, not permission to bypass verification.

Apple documents native-image inference, axial Z and fixed `f_px` on the actual input raster: https://github.com/apple-aiml-research/ml-depth-pro-2 . Start with L/4 MP; H+/4 MP is a separate comparison. GPU memory admission is a heuristic, not a guarantee. A native 15.9 MP input may require a smaller checkpoint or an independently qualified tiled method. No silent resize or retry.

Sapiens2 normal API: https://huggingface.co/docs/transformers/v5.25.0/en/model_doc/sapiens2 . The exporter records the raw network output and input raster separately from the postprocessed target grid. A 4 MP output raster does not imply 4 MP independently inferred normal detail. The reviewed public model zoo lists 0.4B, 0.8B, 1B and 5B normal heads; do not assume a dedicated 4K normal head is downloadable. Use a reviewed Transformers version and explicit checkpoint revision. Axis conversion must be verified, not guessed from display colors; normal agreement is sign-invariant and does not certify the axes.

## Windows test sequence

Use the existing `.sharp2-worker-py313` from the last reports. Install semantic extras only after the constraint dry-run as planned. SAM 3D Body remains independent in `.sharp2-worker-sam3d` and is not required for this stage. All examples use PowerShell in Sharp2:

```powershell
cd Q:\GS_Tools\Sharp2
$worker = "$PWD\.sharp2-worker-py313\Scripts\python.exe"
& $worker -m pytest -q test_hd_anatomy.py test_anatomy_detail.py test_qualify_anatomy.py test_camera_resolver.py test_source_adapters.py test_subject_mask.py test_sapiens_guidance.py
$job = 'Q:\GS_Tools\Sharp2\validation_reports\7g-20261209-165029-db6740c4\subject_a_physical_45mm\jobs\20261209-165318-2aecced9'
$root = "$PWD\validation_reports\hd-subject_a-$(Get-Date -Format yyyyMMdd-HHmmss)"
$ctx = "$root\context"
& $worker .\hd_context.py $job --output $ctx --max-mp 4
if ($LASTEXITCODE -ne 0) { throw 'HD context failed' }
& $worker .\hd_evidence.py $ctx dp2 --model l --output "$root\dp2-l"
if ($LASTEXITCODE -ne 0) { throw 'DP2 evidence failed' }
```

DP2 uses the installed upstream loader (can download its own checkpoint if absent); no packages are installed. Mask/normal workers default to local-only; use `--allow-download` explicitly. The existing Sapiens pointmap CLI may download a checkpoint. Do not run these models simultaneously. Use a new directory for each variant.

```powershell
$matrev = (& $worker -c "from huggingface_hub import HfApi; print(HfApi().model_info('facebook/sapiens2-matting-1b').sha)").Trim()
& $worker .\hd_evidence.py $ctx mask --revision $matrev --allow-download --output "$root\mask"
if ($LASTEXITCODE -ne 0) { throw 'HD mask failed' }
Invoke-Item "$root\mask\mask.png"
```

After checking the mask, use the existing `sapiens_hf_export.py` against `$ctx\rgb.png`, the NPZ `$root\mask\evidence.npz`, a model revision and a verified `$pointAxes` JSON matrix mapping native XYZ to camera XYZ. If the pointmap reprojection fails, inspect the implicit camera; do not bypass the gate. For normals provide a separately verified `$normalAxes` matrix. These are deliberately not invented.

```powershell
# Set $pointAxes and $normalAxes to the independently verified convention JSON first.
$ptrev = (& $worker -c "from huggingface_hub import HfApi; print(HfApi().model_info('facebook/sapiens2-pointmap-1b').sha)").Trim()
& $worker .\sapiens_hf_export.py "$ctx\rgb.png" "$root\mask\evidence.npz" "$root\pointmap.npz" --axes $pointAxes --revision $ptrev
if ($LASTEXITCODE -ne 0) { throw 'Pointmap failed' }
$normrev = (& $worker -c "from huggingface_hub import HfApi; print(HfApi().model_info('facebook/sapiens2-normal-1b').sha)").Trim()
& $worker .\hd_evidence.py $ctx normals --model facebook/sapiens2-normal-1b --revision $normrev --axes $normalAxes --allow-download --output "$root\normals"
if ($LASTEXITCODE -ne 0) { throw 'Normals failed' }
& $worker .\qualify_hd_anatomy.py $ctx "$root\dp2-l\evidence.npz" "$root\pointmap.npz" --normals "$root\normals\evidence.npz" --output "$root\comparison" --device cuda
```

Omit `--normals` for DP2/Sapiens-only ablation. Qualification checks camera/RGB fingerprints, accepts only the projected Sapiens source, then outputs Sapiens before relative scaling, scaled base, DP2, candidate and detail/admission maps. Report `camera_rejected` is a legitimate result. Repeat with SubjectA auto, SubjectB, Composite, then with H+ or increased resolution if admitted. For resolution comparisons keep model, focal policy and tested filter scale explicit. No generated surface here has been proven anatomically correct. 7G.1B audits and MHR remain independent; do not change Gaussian transport until actual visual comparisons support it.

Return the context, evidence reports and comparison reports; no need to send large NPZ maps initially. Actual model inference, Windows/PowerShell, VRAM and CUDA rendering remain untested here. No remote GitHub change.
