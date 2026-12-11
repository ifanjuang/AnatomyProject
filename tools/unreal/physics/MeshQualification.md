# Mechanical qualification and provider version policy

2026-12-05 upstream review. This is a candidate matrix, not a local
installation report or a GPU qualification result.

## Version targets

- USDCraft: 2.0.0, Python >=3.12,<3.13, NumPy >=2.4.1.
  Use an isolated worker and a pinned reviewed commit; do not install into
  the Human Asset Baker, ComfyUI, or the renderer.
  https://github.com/NVlabs/USDCraft/blob/main/pyproject.toml
- Newton: latest stable v1.8.0 (425db81).
  https://github.com/newton-physics/newton/releases/tag/v1.8.0
- Warp: latest stable v1.20.0 (40c0224). Compare with the Newton v1.8.0
  release-qualified Warp 1.19 series; do not assume latest is qualified.
  Older driver path: Warp 1.17.0 for R545-R579 as documented by Newton.
  Verify driver, wheel runtime and actual VBD simulation before promotion.
  https://github.com/NVIDIA/warp/releases/tag/v1.20.0
  https://newton-physics.github.io/newton/1.8.0/guide/installation.html
- OpenUSD: upstream v26.11 candidate; keep USDCraft's own dependency
  resolution separate until its exporter is tested on this version.
  https://github.com/PixarAnimationStudios/OpenUSD
- fTetWild: upstream wildmeshing/fTetWild; pin exact reviewed commit and
  build options before qualification; no unverified version claim.
  https://github.com/wildmeshing/fTetWild
- CGAL: 6.2.1 stable reference; 6.3 remeshing improvements announced.
  https://cgal.github.io/cgal-web/2026/11/16/Tetrahedral_remeshing_speedup/
- MHR: latest release v1.2.2 (137525d); converted assets identical to
  v1.2.1. Test LOD and asset compatibility; keep model and code revisions
  separately recorded.
  https://github.com/facebookresearch/MHR/releases/tag/v1.2.2
- Sapiens2, Depth Pro 2, ML-SHARP, SAM 3D Body, Marigold V2: use the
  official upstream projects and record the precise Git commit and model
  checkpoint hash for each worker. No checkpoint has been upgraded here.
  See tools/sapiens_physics_baker/docs/PROVIDER_COMPATIBILITY.md.
- Unreal 5.9 Preview 2 is the identified preview candidate. Keep the
  existing renderer unchanged and require compilation on the target build.
  https://forums.unrealengine.com/t/preview-2-unreal-engine-5-9-preview/2852840
- Unity: do not upgrade the existing Unity project implicitly as part of
  an offline baker change. Editor/package compatibility is a separate gate.

Never use unpinned main as an installation lock. Record upstream version,
exact revision, dependency lock, model hash where relevant, driver, hardware,
license, and test results. Promote a candidate only after compatibility and
regression tests pass; keep the previous working lock for rollback.

## New common qualification primitives

mesh_qualification.py provides qualify_rest and qualify_deformation. All
coordinates use meters. The rest connectivity, node order, and anatomical
region IDs are explicit and shared by every solver. No repair or orientation
change is made silently. Reports contain:

- repeated vertex, duplicate element, nonmanifold face and adjacent face
  orientation diagnostics;
- signed and absolute element volumes, minimum mean-ratio quality and
  condition number;
- deformation gradient F = Ds Dm^-1, determinant J, principal stretches;
- reference-volume-weighted total volume ratio and mean absolute local
  volume error, including per-region metrics.

Engineering rejection thresholds are configurable and are not biological
material properties. The checks do not prove global non-intersection,
contact correctness, closed surface validity or anatomical accuracy.
No runtime integration or automatic asset conversion is enabled yet.

Run:
    python -m unittest discover -s tools/unreal/physics -p test_mesh_qualification.py -v

Next integration gates: qualify actual output of the isolated geometry worker,
then compare a common compression/flexion fixture under XPBD and Newton,
preserving topology and reporting both solver configuration and measurements.
Only then connect the reports to asset qualification and the .sphys
production gate. Existing source appearance and scale lock remain authoritative.

## Candidate Newton environment

Create a disposable venv, not the existing ComfyUI environment. From the
repository root, install requirements-newton-candidate.txt into it. Then run:

    python tools/unreal/physics/qualify_environment.py newton --expect-package newton=1.8.0 --expect-package warp-lang=1.20.0 --output newton-environment.json

The probe fails before backend imports on package mismatch. A successful
capability probe is not a mechanical benchmark or a complete dependency lock.
