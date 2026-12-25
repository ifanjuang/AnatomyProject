# Simulation complexity gates — AnatomyProject

Proposal supplementing [anatomy plan](BIOMECHANICS_ANATOMY_PLAN.md). Independent axes: anatomical detail A1 automatic rig/mesh proxy, A2 atlas compartments, A3 individually measured anatomy; simulation S0–S7; mechanical resolution LOD; solver and execution mode. Do not equate detail with validation. Levels are cumulative qualification gates, not a requirement to execute every mechanism at runtime.

| Level | Increment | Tests / gate |
|---|---|---|
| S0 | Static appearance, no simulation | Baseline geometry, UV, GS covariance, scale/frame/hash; no visual drift |
| S1 | Prescribed rig, skinning, pose correctives | Rest identity, joint mapping, rigid motion invariance, held-out pose silhouette, no crossings |
| S2 | Passive homogeneous elastic proxy, fixed anchors | Compression/shear, force-displacement, recovery, anchor residual, timestep convergence |
| S3 | Mass, gravity, inertia, damping | Static equilibrium without double sag; release, phase lag, overshoot, decay, energy balance |
| S4 | Near incompressibility and contact | Local J=det(F), total volume, lateral displacement, force, penetration, no inverted elements; compare compressible baseline |
| S5 | Layered passive tissues, interfaces | Continuous material gradients, mass balance, sliding/attachment, interface traction and no gaps/interpenetration |
| S6 | Active muscle fibers, tendon attachments | Prescribed activation ramp, shortening/force, relaxation, zero activation reproduces S5, joint moment comparison |
| S7 | Experimental biomechanics | Bath C3D/OpenSim replay, time alignment, joint/force residuals, activation estimates; independent surface measurements for tissue validation |

## Experiment matrix

Forearm: S0–S5, fixed pose, probe indentation and release; reuse Newton contact and AnatomyFleshRig. Thigh/calf: S1–S7, prescribed gait then Bath replay; Bath does not directly validate tissue deformation. Shoulder/elbow: S1–S5, pose sweep, skin folds, contact and sliding. Do not require active muscle implementation to qualify passive contact. Each experiment compares previous level and one added mechanism; fixed inputs, topology, scale, loads, time grid and output sampling where possible. Record solver-specific differences. If a level changes topology, use a common surface observation and document remapping.

## Gates and metrics

Before execution declare tolerances derived from measurement uncertainty, mesh resolution and intended use. Synthetic tests: finite values, positive rest volumes, no inverted accepted elements, pinned-node error, deterministic replay within declared tolerance, convergence under timestep and mesh refinement. Report local J distribution and worst case, global volume, mass, contact force/penetration, displacement, recovery, phase, energy/work balance. No universal arbitrary percentage for biological validation. Reject invalid states and retain last valid render. Distinguish unsupported, not tested, failed, synthetic CPU passed, GPU passed, real-data passed, UE native passed and VR passed. A higher level never inherits qualification automatically.

## User interface and runtime

Existing global Expert switch and contextual inspector; standard presets S0–S7 expose only supported qualified combinations. Experimental combinations clearly labelled. Controls for gravity, load/probe, motion playback, pause, single step, reset, replay, side-by-side baseline; show regions, anchors, displacement, J, contact and solver diagnostics. Do not silently downgrade or enable unsupported mechanisms. Runtime material changes only when solver supports them; topology/compartment changes require bake. Preserve appearance, resource dependencies and immutable experiment manifests.

## Execution

Reuse tissue_field.py, existing XPBD/Newton/NeDO cases, tet_bridge.py and AnatomyFleshRig. Offline reference first, UE replay second, native simulation third, stereo VR last. Mechanical LOD independent of GS density. Record timestep/substeps/iterations, wall time, peak VRAM, CPU/GPU transfer and stereo frame time on RTX 4090 24 GB. Compare hybrid skinning/pose correctives, local simulation and offline ML Deformer without claiming equivalence. No new implementation or qualification in this documentation.
