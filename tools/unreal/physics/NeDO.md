# NeDO experimental backend — phase 1

Upstream: https://github.com/zhojyu/nedo at ef77a7c9738d705e24c7d5644e4ef968ea6f485a
Version 0.1.0, simplified inference implementation, Apache-2.0 repository.
Checkpoint checkpoints/2026-12-05.pt. No weights or third-party source vendored.
Check data/checkpoint terms independently before redistribution.

Use upstream environment.yml as the first reproducible baseline: Linux NVIDIA,
Python 3.14.8, Torch 2.14.1+cu126, Warp 1.18.0 CUDA 12 wheel,
NumPy 2.5.3, SciPy 1.18.1, trimesh 5.1.1. Do not mix with Newton or ComfyUI.
WSL2 is a candidate, not qualified. Upgrade dependencies individually after baseline.

## Scope

The canonical NPZ case explicitly declares right-handed Y-up meters, rest and
initial positions, velocity, tetrahedra, regions, per-element density and Young
modulus, one shared Poisson ratio, pinned mask and a per-step pin trajectory.
No hidden material conversion. NeDO's scalar stiffness multiplier cannot express
the existing directional Tissue field or different Poisson ratios. No automatic
conversion from camera coordinates or .sphys. No contacts in phase 1.
The runner preserves original node and element order; it does not use Morton
reordering. It uses the official checkpoint loader with weights_only=True.

## Run locally with a qualified NVIDIA environment

From the repository root in the NeDO environment:

    git clone https://github.com/zhojyu/nedo /path/to/nedo
    git -C /path/to/nedo checkout ef77a7c9738d705e24c7d5644e4ef968ea6f485a
    # Create/activate upstream conda environment according to README.
    PYTHONPATH=tools/unreal/physics python -c "import numpy as np; from nedo_case import compression_case; np.savez('compression.npz', **compression_case())"
    sha256sum /path/to/nedo/checkpoints/2026-12-05.pt
    python tools/unreal/physics/nedo_runner.py compression.npz --upstream /path/to/nedo --weights /path/to/nedo/checkpoints/2026-12-05.pt --sha256 VERIFIED_SHA256 --out nedo-compression

Use the independently verified expected checkpoint SHA256, not an arbitrary
download. The runner requires an exact clean source revision. It records
synchronized eager step timings, PyTorch allocator peak memory (not total
process VRAM), mesh deformation metrics and pin residuals, plus hashes.
Eager correctness timings are NOT equivalent to optimized CUDA Graph throughput.
The result is a diagnostic mechanical rollout, not an approved runtime asset.

CPU tests:
    python -m unittest discover -s tools/unreal/physics -p test_nedo_case.py -v

## Next gates

1. Reproduce upstream beam stiffness/mass and squishy-ball demos with their
   original configurations. Record real GPU timings and failures.
2. Execute the common compression case, compare XPBD/Newton on matching
   geometry, loading schedule and quality criteria. Constitutive laws differ;
   do not interpret matching Young modulus as matching material response.
3. Qualify collision/DAT and separate clothing surfaces and attachments.
4. Evaluate CUDA graph/interop before proposing a native HLSL port.
5. Connect accepted trajectories to existing Gaussian transport only after
   initial pose invariance and render qualification.

No production renderer, shader, package format or default solver is changed.

## Common CPU reference and comparison

Use exactly the same compression.npz file generated above:

    python tools/unreal/physics/xpbd_case_runner.py compression.npz --out xpbd-compression
    python tools/unreal/physics/compare_mechanical_rollouts.py compression.npz xpbd-compression nedo-compression

XPBD uses mass lumping per tetrahedron, volume compliance V/K and a reduced
edge stiffness weighting 6*mu*V/L^2 summed over incident tetrahedra.
This is explicitly heuristic, not constitutively equivalent to Neo-Hookean;
calibrate against force/displacement and shear tests before ranking solvers.
The comparison independently checks topology, hashes, time grid, initial
positions, pin residuals, inversions and principal stretches. It reports
free-node RMS differences only on common frames and never qualifies a
partial rollout. CPU reference vs GPU step timings must not be interpreted
as a runtime speedup. Neither backend enables contacts in this fixture.

## Native Newton reference and additional loading protocols

Newton v1.8.0 native ModelBuilder.add_particle/add_tetrahedron APIs preserve
rest IDs, per-element Lamé parameters and lumped particle masses. Call color()
before finalize(). Initialize simulation state separately from model rest.
Massless pinned particles are prescribed before each step; output residuals
are checked without post-correcting positions. Contacts are disabled. The
Newton stable Neo-Hookean kernel internally converts conventional lambda to
lambda+mu; do NOT apply that shift again. NeDO's default lame_shift=True
performs the corresponding conversion. XPBD remains a reduced model.

From the repository root, using separate solver environments:

    python tools/unreal/physics/mechanical_protocols.py shear shear.npz
    python tools/unreal/physics/newton_case_runner.py shear.npz --out newton-shear
    python tools/unreal/physics/xpbd_case_runner.py shear.npz --out xpbd-shear
    python tools/unreal/physics/compare_mechanical_rollouts.py shear.npz newton-shear xpbd-shear

Protocol names: compression, shear, flexion (rigid top plate rotation in
radians about the lower plate center), release (compression then return to
original boundary positions; not free relaxation). All keep the same rest
mesh, material assignment, dt and pin IDs. Default amplitude .2 denotes
20% compression/shear or .2 rad flexion. None constitutes an anatomical
joint or contact test. Native Newton GPU execution remains unqualified;
CPU tests cover conversion and the reference XPBD protocols only. Host
copies in the Newton diagnostic runner make its timings unsuitable for
real-time ranking. Contact tests require a new explicit case schema.
