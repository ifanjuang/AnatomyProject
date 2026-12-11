# Dev14.23.7F — consolidated local release candidate

Base: distributed 7F.2 (`047e07d`). Intermediate unarchived changes were not
available and were reconstructed from that bundle. No change to dependency
constraints, source pins, engine catalogue, worker profile, UE5 or Unity.
Do not overwrite local environment files or run setup for this patch.

## Why the regional branch is separate

Real Windows run `multisource-20261209-093228-7044e4e9` passed its process
checks, but its detailed native transport report recorded
`spatial_depth_disagreement`, not a failed Gaussian transformation. 986499
fixed pairs, 64 usable tiles, relative scale 1.2145777625, max tile log
residual 0.28286868 (limit 0.12), exact residual-tail fraction 0.13083034
(limit 0.10). 43 tiles / 665635 fixed pairs (67.47%) fall within the regional
median limit; these are agreement subsets, not verified geometry. The ordinary
global gate remains unchanged.

`regional_proposal.py` estimates one hypothetical similarity, optionally on
an eroded explicit subject mask. It requires the existing coverage/scale
limits and at least four compatible tiles, then reuses `depth_admission`
and `robust_fusion.solve` with the scale frozen. No per-region scaling,
no promotion of partially admitted weights, no cross-boundary fill. The
solver changes a log-Z correction field, not native positions directly.
Large disagreement remains unknown pending further observations; this
conservative branch does not solve all structural discrepancies. The
regional experiment is always non-publishing, even if its own numerical
checks pass. The original global report remains available.

## Active detail preservation and local retry

`relief_field.py`: fixed-grid native raster proxy, same-surface candidate
edges, multiscale 3D chord angles at strides 1/2/4, directional regularisation
weights, and bounded graph-distance falloff. Edge costs use 3D chord length
relative to local projected ray spacing. Native depth jumps and ambiguous
steep edges cut the graph. The score starts at 5 degrees and saturates at
25 degrees; anchor amplitude is reduced near features. The halo is four to
eight normalized graph cells, not a measured physical radius. Existing
screened multigrid solver is reused; no independent metric normal integration
or new neural model is required for regional replay.

`relief_guard.py`: before committing a candidate, after existing RGB/ED and
pointwise log-moment protections, inspect fixed native same-layer plausible
chains. Reject lost features (>25% of >=5 degree native turns), excessive
new turns (>5 degree gain), lost comparable chords, and new native 3D gaps.
Unknown/steep/occlusion boundaries are not connected. These are experimental
unsigned chord and support proxies, not certified principal curvature, signed
crest/valley geometry or physical continuity. A conservative rejection does
not imply an incorrect image or object.

Initial trial at 0.5. If the geometry gate rejects it, project the affected
native rows and all vertices of implicated stencils onto the original source
raster. Seed a bounded same-graph attenuation halo; correction is 25% of its
original magnitude at the seeds, with smoothstep return to full magnitude.
Recompute transport and covariance from the ORIGINAL baseline, not a partly
modified candidate. The original target still controls the log-moment gate.
If the local retry fails, try original field at 0.25 and 0.125. Persist trial
variants, gate reasons, affected rows, attenuation and the actual used target
for the differential audit. No densification, subdivision or repair of unseen
surfaces. Standard transport also receives the new 3D transaction guard;
directional field construction is specific to regional replay for now.

## Reuse the already computed job (Windows)

```powershell
cd Q:\GS_Tools\Sharp2
$job = 'Q:\GS_Tools\Sharp2\validation_reports\multisource-20261209-093228-7044e4e9\jobs\20261209-093249-aebccd74'
.\replay-native.ps1 -Job $job -Regional -PerspectiveAudit -PerspectivePreset vr
```

This loads the existing sealed native/grade PLYs and DP2 cache; it does not
rerun SHARP/DP2. It creates a new output directory outside the producer job.
Optional `-ReportDir <new directory>`, `-SubjectMask <aligned PNG or alpha.npz>`,
`-PerspectiveMaxPixels 1000000`. Without `-Regional` this script replays only
the unchanged global scale gate with strengthened transport validation.

The `regional_proposal` object holds the numerical result. `native_transport`
reports `rollback` or `regional_diagnostic_candidate` (not an export). If
accepted and requested, `regional_perspective/report.json` and the per-view
PNGs/NPZs hold the in-memory paired orbit audit: 17 fixed views, up to 8 extra,
±45 degrees. No PLY is written. On rollback it records skipped_no_candidate.
The paired perspective assessment is diagnostic, not a hard multi-view truth
criterion; the images are novel projections of two estimated reconstructions.
The regular published single-view path can still be assessed with the previous
`perspective_audit.py` CLI. `maps.npz` and `deformation_audit.npz` contain the
new per-pixel and per-primitive evidence when available.

## Subject masking (optional)

Manual grayscale PNG must match cached image exactly. `alpha.npz` with exact
`image_sha256` can now be supplied to either `subject_isolation.py` or regional
replay. A soft alpha is classified into background (<=0.01), subject (>=0.99),
and unknown. Existing erosion and contribution-mass isolation remain in place.
The model alpha is not a calibrated probability. Occluded and uncertain
Gaussians are retained rather than guessed. No automatic opacity/color edits.

`subject_mask.py` can optionally generate human alpha with the existing
reviewed Transformers SAPIENS2 model contract. Upstream documentation for
5.24.1 shows `AutoModelForImageMatting` and `post_process_image_matting`;
checkpoint preprocessor uses full-image resize, no crop/pad. The reviewed
checkpoint `facebook/sapiens2-matting-1b` latest visible commit prefix was
`88b7907` at review time. Requires explicit pinned revision; actual resolved
commit recorded. No package install; downloads disabled by default, allow
explicitly if needed and after reviewing the model license. This is a separate
worker invocation, not coupled to SHARP inference. Real inference unqualified.

```powershell
. .\worker-env.ps1
$maskDir = Join-Path (Split-Path (Split-Path $job)) 'subject-matte-7F'
& $Sharp2Python .\subject_mask.py $job --output $maskDir --revision 88b7907 --allow-download
.\replay-native.ps1 -Job $job -Regional -SubjectMask "$maskDir\alpha.npz" -PerspectiveAudit
```

To remove background on the original native reference, explicitly use a new
output directory and inspect the mask/row labels before requesting export:

```powershell
. .\worker-env.ps1
. .\cuda-env.ps1
& $Sharp2Python .\subject_isolation.py $job "$maskDir\alpha.npz" --output <NEW_DIRECTORY>
# Add --export only with a different unused output directory.
```

SAM mode supports **explicit selected indices** from sealed existing
`semantic_worker.py` proposals (`--sam-proposals <NPZ> --segments 0 2`, for
example). Indices are not guessed; inspect the masks before choosing. New SAM
proposal files include source RGB hash and image grid; old unsealed files are
rejected. No SAM3-specific integration or desktop UI selection added.

## Windows preflight

`cuda-env.ps1`, dot-sourced by `qualify-multisource.ps1` and
`replay-native.ps1`, selects the active worker's toolkit version, validates
NVCC, initializes an x64 MSVC environment (14.44 for CUDA12.8), resolves
Visual Studio via `vswhere` or `SHARP2_VS_PATH`, filters competing CUDA paths,
selects actual visible GPU architectures and checks ninja. A different toolset
can be explicitly supplied via `SHARP2_MSVC_TOOLSET`. Other profiles still
require their own qualification. Existing isolated extension cache is retained;
no cache purge or changes to local registry. Native raster smoke test now
precedes geometric tests. Process-only changes. PowerShell execution and actual
CUDA compilation not tested on the Linux development host.

## Tests

Full CPU test suite returned `pytest.main()==0`: **728 passed, 31 skipped**,
with the final summary at 38.72 s. The outer Python process did not terminate
before the tool timeout after the pytest return marker; do not describe this
as a clean process exit. Targeted final suite terminated normally (28 passed,
4 skipped). CPU test scene (576 primitives): the global gate rejects, initial
regional trial at 0.5 is rejected by 84 changed-turn stencils, local attenuation
at the same strength accepts 240 changed rows and zero changed-turn stencils;
17 virtual views evaluated, no PLY. Native CUDA, Windows script execution,
SAPIENS2 weights/inference, the user's full-resolution actual candidate and
independent geometric accuracy are not qualified here. No remote push.

Research reviewed: discontinuity-aware normal integration (BiNI and Meta's
`surface_normal_integration`); the existing screened solver is deliberately
reused, not a claim of implementing these methods. SAPIENS2 matting model
card and Transformers 5.24.1 documentation; no external source code copied.

- https://www.ecva.net/papers/eccv_2022/papers_ECCV/html/3202_ECCV_2022_paper.php
- https://github.com/facebookresearch/surface_normal_integration
- https://huggingface.co/docs/transformers/v5.24.1/en/model_doc/sapiens2
- https://huggingface.co/facebook/sapiens2-matting-1b/blob/main/preprocessor_config.json
