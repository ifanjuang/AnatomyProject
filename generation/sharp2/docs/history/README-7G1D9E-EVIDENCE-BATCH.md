# Sharp2 9E — independent HD evidence

Base: supplied archive 500b62d plus real-binding, camera-lock, native-audit, opacity-encoding patches. This increment adds optional scripts and tests only; no production defaults, model installation, camera change, Gaussian edit, or 9F. All 11 prepared contexts (10 original files, SubjectA has two camera hypotheses) reported `context_ready`, all `metric_validated:false`.

## Windows workflow

Use existing initialized `$worker`. The five prepared reports have the same inventory SHA. Explicit labels preserve both SubjectA cameras. Composite is a projection diagnostic until a single central projection is established; do not merge it with other subjects. Groups are operator-defined, not identity verification. Run stages serially. DP2 may fetch its own checkpoint. SAPIENS local-only unless `--allow-download` is passed; resolve full revision once and keep it. The model metadata/processor contract may fail on an unreviewed local Transformers version; no package upgrades in Sharp2.

```powershell
$root = 'Q:\Outputs\Sharp2_9E_qualification\real-20261210-133637-961'
$prepared = @(
    '--prepared','SubjectA45',"$root\subject_a-physical-context\prepared-views.json",
    '--prepared','SubjectADP2',"$root\subject_a-dp2-context\prepared-views.json",
    '--prepared','Mono',"$root\mono-contexts\prepared-views.json",
    '--prepared','GroupC',"$root\louan-contexts\prepared-views.json",
    '--prepared','SubjectB',"$root\subject_b-contexts-v3\prepared-views.json"
)
$work = "$root\evidence-$(Get-Date -Format yyyyMMdd-HHmmss-fff)"
& $worker .\prepare_9e_evidence.py @prepared --stage dp2 --output "$work\plan"
if ($LASTEXITCODE -ne 0) { throw 'Evidence preflight blocked' }
# First run independent monocular cases, then the seven independent multi-group views.
$mono = @('--case','SubjectA45:SubjectA_mono_001','--case','SubjectADP2:SubjectA_mono_001','--case','Mono:SubjectB_mono_001','--case','Mono:Composite_mono_001')
& $worker .\prepare_9e_evidence.py @prepared @mono --stage dp2 --depth-model l --run --output "$work\dp2-mono"
# Check reports, then repeat with explicit multi case IDs or use the two group reports only.
$multi = @('--prepared','GroupC',"$root\louan-contexts\prepared-views.json",'--prepared','SubjectB',"$root\subject_b-contexts-v3\prepared-views.json")
& $worker .\prepare_9e_evidence.py @multi --stage dp2 --depth-model l --run --output "$work\dp2-multi"
```

SAPIENS2 segmentation is independent of the mesh. The 29-class taxonomy is read from model config, no numeric class assumptions. Full-image resize must be explicitly present in processor metadata; no crop/pad accepted. `labels.png` is a categorical preview only, `evidence.npz` preserves exact labels, RGB/K/context hashes, and taxonomy; `report.json` has counts, native model input and output sizes, model revision and artifact hash. A 4 MP raster is not 4 MP independent segmentation inference. Argmax labels/erosion do not establish correctness or calibrated confidence.

```powershell
$matrev = (& $worker -c "from huggingface_hub import HfApi; print(HfApi().model_info('facebook/sapiens2-matting-1b').sha)").Trim()
$segrev = (& $worker -c "from huggingface_hub import HfApi; print(HfApi().model_info('facebook/sapiens2-seg-1b').sha)").Trim()
& $worker .\prepare_9e_evidence.py @prepared @mono --stage mask --mask-revision $matrev --allow-download --run --output "$work\mask-mono"
& $worker .\prepare_9e_evidence.py @prepared @mono --stage segmentation --seg-revision $segrev --allow-download --run --output "$work\seg-mono"
```

Repeat with `@multi` instead of `@prepared @mono` and new output folders after reviewing monocular results. Each stage produces `batch-report.json`, per-case `worker.log`, and sealed native evidence. Partial failures are nonzero exit, but successful cases remain untouched. Re-run only selected failed `--case LABEL:ID` into a fresh output. No automatic fallback or lower-resolution retry. For normals, use `--stage normals --normal-revision FULL_HASH --normal-axes JSON` only after independently verifying axes (see 7G1D). For Sapiens pointmap, use existing `sapiens_hf_export.py` and 7G1D camera/reprojection gate; no guessed pointmap axes. The two SubjectA cases are deliberately independent, even when RGB is equal, because the evidence seal includes a distinct camera context.

## Semantic region bridge

`hd_semantics.py regions` converts independently generated image segmentation to the existing `prepare_9e_binding.py observation` contract, **only with an explicit reviewed label-to-region mapping** and common namespace shared by the canonical template. Mapping JSON keys: `model`, `revision`, `region_namespace`, `mapping` (dictionary from exact model label string to nonnegative integer template region ID), `erosion_px` (default 2). Unmapped pixels stay -1/false; each source label is eroded independently even if two labels map to the same region ID; background labels cannot be mapped. Do not select hair/clothes/occlusions as skin. Never derive an independent observation region from the mesh's own nearest face. Store mapping file in a dedicated config folder; write result outside it and source folders. Use `--output` new independent directory; produced `regions.npz` and `report.json` feed the existing binding manifest. Actual FLAME/MHR face labels and seam-aware UV resources are still missing. No synthetic UV chart substituted.

## External models

For RDF, supply separate reviewed environment and repo, use `--stage rdf --rdf-python PATH --rdf-repo PATH`, first plan without `--run`. It checks reviewed upstream blobs and four local assets before inference; passes vertical FOV computed from exact centred K, never changes camera; verifies output seal and official camera replay. A half-pixel or camera mismatch reports `camera_mismatch` rather than accepting. Existing `rdf_native_export.py` requires exact reviewed upstream source. For SAM 3D Body use separate official Python 3.11 worker (see `README-7G1B.md`); existing `sam3d_body_export.py` pins b5c765a and requires trusted local checkpoints and explicit aligned person mask. Never feed an unreviewed trimap as a binary person mask. No automatic checkpoint download or installation for RDF/MHR. Pixel3DMM remains comparator, no conversion of incompatible FLAME templates.

## Qualification

CPU Linux: 81 tests passed including 17 new tests (batch plans, duplicate labels, source tamper, stage failure, seal, mapping, erosion, no implicit RDF environment); model subprocess tests are mocked. Native model inference, Windows, external dependencies and real geometry still need qualification. `F_ready` and `real_anatomy_validated` remain false. Official sources: https://huggingface.co/docs/transformers/v5.25.0/en/model_doc/sapiens2 ; https://huggingface.co/facebook/sapiens2-seg-1b ; https://github.com/LinzhouLi/RealDenseFace ; https://github.com/facebookresearch/sam-3d-body .
