# Recent physics research 2025–2026

Research candidates from the December 25 discussion. Bibliographic metadata, availability, licenses and performance claims require independent verification before adoption. No installation or execution claimed.

## Subject personalization and materials
- [Personalized inertial parameter estimation from body hulls (2026)](https://doi.org/10.1371/journal.pone.0349886), [Zenodo candidate](https://zenodo.org/records/15791380): estimate segment mass, center of mass and inertia from body envelope. Compare MHR uniform-density baseline, enforce total measured mass, positive inertia tensors and consistent frames. Do not infer stiffness from mass distribution.
- [Medical imaging-informed musculoskeletal models (2026)](https://doi.org/10.1371/journal.pcbi.1014073), [code](https://github.com/katya-stanzy/thin-plate-spline_personalised_muscoloskeletal_model), [data](https://doi.org/10.17605/OSF.IO/QANVW): candidate TPS anatomical fitting; validate Jacobians, landmarks, intersections and held-out geometry.
- [Velocity-dependent nonlinear elasticity of forefinger tissue (2026)](https://www.nature.com/articles/s41598-026-40018-3): candidate population response envelopes for finger contact; retain loading rate, region and uncertainty, do not generalize to other tissues.
- [Dynamic Monitoring of Deep Tissue Modulus (2025)](https://doi.org/10.1002/advs.202519009): candidate activation-dependent material calibration.
- [Constitutive theories of soft biological tissues (2025)](https://doi.org/10.1016/j.euromechsol.2025.105634): material-law selection and provenance.
- [Multimodal indentation (2024)](https://doi.org/10.1016/j.jmbbm.2024.106572), [extremity template models (2022)](https://pmc.ncbi.nlm.nih.gov/articles/PMC9377586/), [abdominal indentation (2024)](https://pubmed.ncbi.nlm.nih.gov/38854855/), [soft tissue characterization review (2023)](https://doi.org/10.1016/j.jtv.2023.02.003): calibration candidates; extract units, constitutive law, loading conditions and uncertainty before using coefficients.

## Robust contact and reference solvers
- P0 [Divide and Truncate / DAT (2026)](https://ankachan.github.io/Projects/DAT/): investigate actual Newton VBD implementation, version, supported collision pairs, self-contact, deformable tetrahedra and planar variant. Do not assume cloth support implies volumetric support. Existing Newton pilot did not qualify DAT.
- P0 [Augmented VBD (2025)](https://graphics.cs.utah.edu/research/projects/avbd/): heterogeneous stiffness and constraints; verify implementation availability and applicability.
- P1 [DiffGIPC (2026)](https://arxiv.org/abs/2610.19091): candidate differentiable inverse calibration.
- P1 [libuipc](https://spirimirror.github.io/libuipc-web/), [pyuipc 0.0.30](https://pypi.org/project/pyuipc/0.0.30/), [samples](https://github.com/spiriMirror/libuipc-samples): GPU reference candidate; verify actual platform, CUDA, Python and license.
- P2 [Barrier-free elastodynamics (2026)](https://simulation-intelligence.github.io/barrier-free/), [YASPS (2026)](https://arxiv.org/abs/2605.23088): extreme compression and custom energies; no real-time claim.
- Baselines [IPC](https://ipc-sim.github.io/), [volume-preserving soft tissue with skin](https://elrnv.com/projects/volume-preserving-simulation-of-soft-tissue-with-skin/), [SoftSMPL](https://arxiv.org/abs/2004.00326).

## Qualification sequence
1. Inspect pinned Newton 1.8.0 baseline and candidate newer release, actual API and DAT support. Isolate environment; no upgrade of existing qualified environment. Record commit, Python/Warp/CUDA/driver, license, feature support. If DAT unavailable for target topology, record unsupported and stop that comparison.
2. Reuse newton_case_runner.py, newton_xr_press.py, mechanical_protocols.py and existing NPZ contracts. Compare same geometry, anchors, loads, time grid and material law, DAT off/on where supported. Separate equal iteration and equal wall-time comparisons. Include sphere/capsule, compression, shear, release, rapid contact, thin layers, self-contact and extreme parameter combinations.
3. Record maximum/percentile penetration, local J and inversion count, force-displacement, residuals, tangential mobility, recovery, energy/work, runtime and peak VRAM. Apply SIMULATION_SAFETY_ENVELOPE.md and SUBJECT_PHYSICAL_TOLERANCES.md. Reject invalid frames, no visual smoothing as qualification. Declare thresholds before runs.
4. Build versioned material library with law-specific parameters, source, units, uncertainty and applicability; separate mass/inertia personalization from constitutive calibration. Compare uniform baseline against personalized segment mass/inertia on held-out subjects. Bath validates gait/forces, not tissue stiffness.
5. Qualify offline IPC/libuipc reference independently; compare only equivalent physical cases. DiffGIPC inverse calibration requires identifiable parameters and independent measurements. No solver replacement without evidence.
6. Replay accepted outputs in UE5.9 before native integration. Benchmark RTX4090 24 GB and Quest 3 stereo, including transfer, bounded retries and frame-time tails. Preserve appearance and GS covariance validity.

Status: documentation only. No external sources newly inspected in this commit, no datasets downloaded, no code or tests executed.
