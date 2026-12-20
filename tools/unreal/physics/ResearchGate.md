# Research gate and backend qualification
Updated 2026-12-04. Scope: Unreal physics laboratory, not Unity or ComfyUI.

For the newer upstream review and the regional mesher-to-solver CPU check, see [Anatomical physics in UE5](UpstreamAnatomyPhysics.md).

Before every new capability:
1. Search recent papers, upstream releases, source changes, tests and open issues.
2. Check exact revision, license (including subcomponents), OS, driver, runtime, ABI and GPU memory constraints.
3. Compare reuse, adaptation and own implementation on the same fixtures.
4. Record evidence, measured results, unresolved limitations and chosen revision. A paper result is not our benchmark.
5. Keep dependencies in isolated environments. No changes to existing ComfyUI, Unity or production renderer. No unpinned integration.
6. Revisit upstream before porting or adding features. Prefer a small adapter over a fork.

## Candidates, not qualified
- Newton 1.8.0, released 2026-11-11, tag v1.8.0 (425db81 abbreviated).
  https://github.com/newton-physics/newton/releases/tag/v1.8.0
  https://newton-physics.github.io/newton/1.8.0/guide/installation.html
  VBD is experimental; improvements to authored rest shapes, DAT, skinned visuals. Candidate for tetrahedral anatomy.
  CUDA 12 support deprecated since 1.7; prefer R580+ and CUDA 13 Warp wheel in separate environment. On older supported drivers consult version-specific guide for Warp 1.17 fallback.
- Kaolin stable v0.18.0 baseline; FreeForm/RKPM development candidate needs exact source revision and API verification.
  https://github.com/NVIDIAGameWorks/kaolin/releases/tag/v0.18.0
  https://github.com/NVIDIAGameWorks/kaolin
  https://research.nvidia.com/labs/sil/projects/freeform/
  https://github.com/nv-tlabs/freeform-eval
  Do not assume stable 0.18 wheel includes RKPM. Use a separate environment and verify the feature.
- Experimental coupling:
  https://github.com/NVIDIAGameWorks/kaolin/tree/master/kaolin/experimental/newton
  Existing Simplicits coupling examples do not establish FreeForm + VBD/DAT compatibility. Qualify separately first.
- Internal XPBD CPU reference remains baseline, not a production dependency.

## Qualification order
A. Record driver/device/Python/package versions and execute real GPU kernels.
B. Run internal unittest discovery and axial fixture. No claims of passing before execution.
C. Run upstream VBD soft body example and FreeForm evaluation on their pinned revisions.
D. Common SI fixtures: homogeneous bar, heterogeneous block, torsion, compression, moving anchors, contact/release.
E. Compare deformation error, volume ratio, penetration, force/displacement, convergence and warmed GPU timings with synchronization.
F. Same pose and covariance bridge test; compare real GS assets with known scale, source order and transform.
G. Measure end-to-end CUDA/DX12 handoff, VRAM and stereo frame-time percentiles on RTX 4090 before choosing direct integration vs native HLSL.
No engine chosen until measurements. No direct Python/CUDA dependency added to UE.

Status: documentation inspected; local GPU execution, source-license audit, exact Kaolin revision and all candidate benchmarks NOT RUN / pending.
