# Dev14.22.8 — upstream audit & dependency contracts (2026-12-05)

## Scope and evidence

Base: cumulative Dev14.22.7 / local merge `10b315b`. All six pinned upstream repositories were compared against their default branches through GitHub. All direct Python imports in non-test root modules were inventoried. This is a dependency/interface audit and targeted regression review, not a proof of every algorithm or a native compatibility certification. No installation, model download, CUDA compilation or Windows execution was performed in the control environment.

### Exact Git revisions reviewed

| Upstream | Dev14.22.7 | Head observed | Decision |
|---|---|---|---|
| [Apple Depth Pro 2](https://github.com/apple-aiml-research/ml-depth-pro-2) | `aa389cbb0b74341664ed663a0966c859905cd6c0` | same | keep |
| [Apple ML-SHARP](https://github.com/apple-aiml-research/ml-sharp) | `cdb4ddc6796402bee5487c7312260f2edd8bd5f0` | `aed6527499ef91cba3b54c18d49a870f25947190` | new modern checkout, legacy preserved |
| [Sharp_Depth_Injection](https://github.com/gitcapoom/Sharp_Depth_Injection) | `4b702aae4e312d5674ad33583cb1b66a857cce4e` | same | keep |
| [SplatReg](https://github.com/Archerkattri/splatreg) | `343e298ac766540a0bc92e7a27b380b9eba4a695` | same | keep |
| [REFINE](https://github.com/ZhangChen2022/REFINE) | `9704c7474155811770806aadc1062036579b7516` | same | keep final-candidate-only wrapper |
| [gsplat](https://github.com/nerfstudio-project/gsplat) | `512d366b67073d77ca099ede742683c165dfc23b` (modern) | same | keep native migration gate |

ML-SHARP is two commits ahead. The upstream `src/sharp/utils/gaussians.py` now flattens the color array before sRGB-to-linear conversion and sets the resulting metadata to `linearRGB`. The other implementation change observed in `src/sharp/cli/render.py` only changes numeric spelling (`2.` to `2.0`). `save_ply` still exports sRGB coefficients for interoperability. Sharp2's existing Enhanced transaction operates on native linear color; no extra conversion is introduced. Direct GS files have their own SH0/display conventions and are not passed through the native SHARP loader indiscriminately.

`sources-lock.json` is now the sole checked-in SHA manifest used by both installers. The modern ML-SHARP source is `sources/ml-sharp-modern`; old `sources/ml-sharp` and the old worker remain unchanged by the modern migration. The installer forces a SHARP package reinstall (upstream package version remains 0.1). Shared source checkouts must already be clean and pinned for the modern migration. A candidate is certified only after the existing CUDA gates and new native PLY round-trip test pass; a previous validation record is not proof of this release's source manifest. On an already-active modern worker, roll back first before attempting a new installation.

## Semantic and model APIs

- Transformers [5.24.1](https://github.com/huggingface/transformers/blob/v5.24.1/src/transformers/models/sapiens2/image_processing_sapiens2.py), [5.25.0](https://github.com/huggingface/transformers/blob/v5.25.0/src/transformers/models/sapiens2/image_processing_sapiens2.py), and [5.26.0](https://github.com/huggingface/transformers/blob/v5.26.0/src/transformers/models/sapiens2/image_processing_sapiens2.py): identical file blob `7e60b35b61d8de476a8867de2a39c4c64ebaca17` observed. Pointmap division by `outputs.scales` and explicit source/target sizes are unchanged. The exporter now accepts these specifically reviewed versions and records the actual processor version. No claim of whole-model or native-runtime parity; `native_contract_probe.py sapiens` exercises the installed processor without loading model weights. Existing masked pointmap reprojection and metric validation still apply.
- The current `semantic-deps.ps1` pins Transformers 5.24.1 and Hub >=1.32,<2. The upstream 5.25.0, 5.25.1 and 5.26.0 `setup.py` require Hub >=2.4,<3 and kernels >=0.19.1,<0.20. 5.24.1 uses Hub >=1.31,<3 and kernels >=0.18.2,<0.19. Thus blindly updating Transformers alone would break the current constraints. Keep 5.24.1 + Diffusers 0.43.0 for the worker until an isolated Hub 2 candidate passes dependency resolution and native inference.
- The semantic cache now hashes relevant runtime package versions and the semantic worker, adapters and GPU configuration source files. A change to the inference software invalidates semantic artifacts. Previously generated standalone outputs remain available; their provenance must be respected.
- DP2 native `depthpro2-h` already exists as a model choice. No second H+ alias is invented; verify model/precision/resolution settings against the exact upstream model before labeling the benchmark H+. DP2 pin is current. Existing manual/automatic focal contracts and independent physical scale are retained.
- LiteCalib 0.2.0 is a published optional candidate (2026-12-03, [PyPI](https://pypi.org/project/litecalib/), source `6a2d9decd175e8c2a240af9723b6cd05ba87dc3f`). Exact revised Python API could not be fetched completely; retain the current optional calibration diagnostic without automatic camera override or installation.
- [VGGT-Omega](https://github.com/facebookresearch/vggt-omega), [RoMa-Omega](https://github.com/davnords/RoMa-Omega): externally managed workers; current local versions/checkpoint hashes are not accessible. Existing wrappers already report backend revision and checkpoint identity (RoMa official-auto identity is weaker than a local checkpoint digest). Retain separate environments; compare on actual calibrated few-view datasets before promoting.
- [COLMAP 4.2.1](https://github.com/colmap/colmap/releases/tag/4.2.1) is a stable candidate. Sharp2's wrapper is BA-only, not a feature extractor or full reconstruction. Do not silently substitute newer global reconstruction or matching pipelines. Native API and output format must be tested before pinning new pycolmap.
- BA safety fix: refuse overlapping input/output paths and existing destinations; refuse nonfinite or negative baseline error; stage a new candidate before publication; on rejection or write failure preserve original data. Candidate remains non-promoted in the few-view pipeline.
- [LichtFeld Studio 0.5.4.3](https://github.com/MrNeRF/LichtFeld-Studio/releases/tag/v0.5.4.3) is a reviewed release candidate; native plugin API and actual installed version not tested. Host remains separate from the worker. ComfyUI providers remain external and cannot be audited from the worker interpreter alone.

## GPU and numerical stack

PyTorch 2.7.1+cu128 / torchvision 0.22.1+cu128 remain pinned during this isolated migration. Newer PyTorch is available, but [2.12 release notes](https://pytorch.org/blog/pytorch-2-12-release-blog/) announce the removal of CUDA 12.8 from the standard release matrix. Do not substitute CUDA 13.x or a newer compiler in an otherwise unchanged migration. Review torch/torchvision/toolkit/driver together in a third candidate environment after gsplat 1.6 passes.

Other direct dependencies (NumPy, SciPy, Pillow, plyfile, OpenEXR, PyAV, OpenCV, psutil, timm) are inventoried. PyAV and OpenCV remain at their existing explicit constraints pending video decode, color, orientation and calibration regression tests. No automatic broad pip upgrade is added. Version inventory of the current interpreter is not an environment lock or a security vulnerability audit.

## Internal implementation review

| Area | Decision |
|---|---|
| Camera, depth, normals, native sampler | preserve explicit conventions and current native-grid contracts; update SAPIENS compatibility and provenance |
| Screened fusion and graph multigrid | keep existing implementation; validate GPU convergence on real UHD data rather than replacing it with a new dependency |
| Jacobian/sigma-point transport, covariance and neighborhood | preserve the tested tensor contract; compare FP32/FP64 and CUDA timings before changing precision |
| Contextual topology, 2/3/4-child proposals, direct color | preserve the current CPU-tested loss-aware implementation; sparse integration remains separate from migration |
| Raster backend | native sparse adapter exists, but needs native parity and connection to local optimizer; dense final transaction remains authoritative |
| Persistent store, transactions and PLY export | preserve rollback and formats; added native SHARP color round trip and safer BA candidate publication |
| UI, LOD, VR, StableSplat/GASP | no migration without host tests and verified interchange contracts; no remote Git merge |

## Read-only audit on Windows

From the Sharp2 folder, using the active worker:

```powershell
.\audit-dependencies.ps1 -Remote -Output audit-current.json
```

Without `-Remote` the inventory does not access the network. The script lists installed package metadata, checked-out SHAs and clean status, and (if requested) upstream HEADs without a checkout or install. Separate service environments need separate inventories; null package values are not proof that the service is absent. Reports are not overwritten.

If the modern worker has already been activated, roll back first:

```powershell
.\migrate-gsplat.ps1 -Rollback
.\migrate-gsplat.ps1 -CudaToolkit "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8" -PrepareOnly -SmokeImage "Q:\Inputs\test.jpg"
```

`-PrepareOnly` validates without switching the default worker. After inspecting the new reports, rerun migration without that switch to activate (the script repeats validation). `-SmokeImage` is optional but recommended for real inference; it can download model weights. Do not interpret an import or synthetic probe alone as a real image/VR validation.
