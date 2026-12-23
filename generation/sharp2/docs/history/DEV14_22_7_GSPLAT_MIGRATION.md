# Dev14.22.7 — gsplat 1.6 migration

The upstream source selected is `nerfstudio-project/gsplat` commit
`512d366b67073d77ca099ede742683c165dfc23b`, version 1.6.0 on `main`.
The commit, its version file, build requirements and sparse API signatures were
checked against GitHub. It is not a stable PyPI release. The CUDA extension was
not built in the CPU-only development container.

## Windows installation and rollback

Extract the cumulative Sharp2 archive over a backup/copy of the existing Sharp2
installation (retain `.sharp2-worker` and pinned `sources/`). Close ongoing
Sharp2 jobs before migration. Open an x64 Visual Studio Developer PowerShell
with an MSVC toolset supported by CUDA 12.8 (VS 2022 toolchain recommended), then:

```powershell
cd Q:\GS_Tools\Sharp2
.\migrate-gsplat.ps1 -CudaToolkit 'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8'
```

If CUDA 12.8 is already correctly selected in PATH/CUDA_HOME, the argument is
optional. CUDA compiler `nvcc` and `cl.exe`, uv and Git are required. The script
retains Python 3.13, Torch 2.7.1+cu128 and Torchvision 0.22.1+cu128 in the dedicated
worker (not the separate ComfyUI environment). It builds for SM 8.9 by default,
with MAX_JOBS=4 unless explicitly overridden. Existing shared model source trees
must be clean and at the pinned revision; the migration refuses to change them.

The candidate is installed into `.sharp2-worker-gsplat16`, with a separate
Torch extension cache. The existing `.sharp2-worker` packages are not replaced.
The exact upstream commit is recorded in `.gsplat-modern.lock`. The script
checks the installed package version, dependency consistency, the dense CUDA
raster/gradients/expected depth, dense-vs-sparse RGB/alpha/color gradients, and,
if present, the old worker's dense outputs on the same small scene. It also runs
Sharp2's test suite and dependency import validation. A reconstruction smoke
test can be requested with `-SmokeImage 'Q:\Inputs\test.jpg'` (may download
model weights). The marker selecting the new worker is only written after all
requested checks pass. Logs, dependency freeze and parity data are in
`validation_reports/gsplat16-*`; the validation record is
`.gsplat-modern-validation.json`. `-PrepareOnly` validates without selecting the
candidate. If compilation or a check fails, the active profile is not changed.

To return to the existing worker:

```powershell
.\migrate-gsplat.ps1 -Rollback
```

Rollback needs the old worker present. `SHARP2_WORKER_PROFILE=legacy` or `modern`
is an explicit diagnostic process override, not a replacement for validation;
remove an existing override to use the persistent selection. Restart the
LichtFeld plugin if it already has a worker process running. Fresh installations
without the old worker cannot compare versions or roll back to that worker.

## Sparse raster API pilot

`RasterBackend.prepare_sparse_colors()` prepares a frozen packed single-camera
projection for arbitrary deduplicated `(row,col)` pixels, preserving occluders,
ordering, projected opacity, and the original Gaussian row mapping. It uses
`build_sparse_tile_layout`, `isect_tiles_sparse`, and
`rasterize_to_pixels_sparse`. It does not recompute the 3D projection and is
valid only while geometry, opacity, camera, and topology are unchanged. The
probe tests noncontiguous pixels and compares the dense and sparse values and
color gradients. Existing transaction/refinement code still uses full-frame
rasterization; sparse integration and UHD performance measurements are not
part of this migration. No claim of CUDA or Windows validation is made here.

Upstream: https://github.com/nerfstudio-project/gsplat/tree/512d366b67073d77ca099ede742683c165dfc23b
API source: https://github.com/nerfstudio-project/gsplat/blob/512d366b67073d77ca099ede742683c165dfc23b/gsplat/cuda/_wrapper.py
