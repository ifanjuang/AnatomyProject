# Anatomical fidelity and hybrid simulation strategy

Companion to [research plan](BIOMECHANICS_ANATOMY_PLAN.md) and [simulation gates](SIMULATION_COMPLEXITY_GATES.md). Proposed design, not runtime implementation.

## Anatomical fidelity independent of simulation complexity

- A1 automatic: rig, skinning, closed surface proxy, landmarks, optional SAPIENS2, regional masks and continuous depth-based tissue priors. Reuse MHR segmentation and Baker. Explicit unknown and confidence. No claim of individual internal anatomy.
- A2 atlas: fit named bones, muscle groups, fascia, fat, skin, tendon attachments and fibers to A1. Compare HIT, FASCIA, SKEL-X, Z-Anatomy, OSSO, SKEL and Z-Twin; availability and licenses must be checked. Constrained fitting, nonintersection, volume and landmark checks, preserve observed surface. Inferred compartments remain inferred.
- A3 individualized: optional registered MRI/CT, measured thickness, body composition and experimental mechanics. Separate measured geometry from calibrated material properties. No assumption that imaging alone identifies stiffness. Consent and data rights required.
All levels share units, frame, scale lock, region IDs, provenance, resource hashes and explicit binding contracts. A2/A3 may run S1; A1 may run passive S2–S4. Unsupported combinations rejected, not silently approximated. Morphology controls rebuild dependent geometry; material controls only invalidate dependent simulation where supported.

## Physical mechanisms and validation

| Mechanism | Method candidate | Isolated test |
|---|---|---|
| Prestress | Gravity equilibrium / inverse rest estimation | No double sag, residual force |
| Elasticity | Stable Neo-Hookean reference, reduced XPBD comparator | Compression and shear, force-displacement |
| Inertia and viscoelasticity | Mass, calibrated rate-dependent constitutive law | Release, phase lag, decay |
| Hysteresis | History-dependent constitutive response | Cyclic loading, dissipated work |
| Near incompressibility | Bulk modulus / volume constraint | Local J, lateral redistribution |
| Mass conservation | Density and rest-volume mass lumping | Total mass, mass invariance |
| Anisotropy and activation | Fiber field, active stress or strain comparator | Activation ramp, force and shortening |
| Tendon and bone coupling | Kinematic supports, attachment constraints | Residuals, transmitted moments |
| Fascia and layer sliding | Interface constraints, friction/contact | Tangential displacement, gaps |
| Joint folds | Pose correctives plus local contact | Elbow/axilla pose sweep, held-out surface |
| Self-contact | Broad/narrow phase and robust constraints | Penetration, no accepted inversions |

Do not treat damping, hysteresis and elasticity as interchangeable. Verify solver capability and parameter units; unsupported mechanisms remain experimental. Declare thresholds before each experiment, compare one increment against previous level. Use forearm contact, thigh/calf gait and shoulder/elbow fold pilots independently.

## Dataset research backlog

Existing candidates: Bath BATH-01341 (kinematics/GRF), AddBiomechanics (processed dynamics), AMASS (motion), Dyna (dynamic surfaces), HIT/SKEL/OSSO/Z-Anatomy (anatomical priors). See linked catalogue for URLs. Missing evidence: paired dynamic surface and force measurements, regional tissue thickness, direction-dependent stress-strain curves, cyclic compression/relaxation, fascia sliding and tendon mechanics.

Additional discovery starting points, not verified datasets: [OpenNeuro](https://openneuro.org/) and [The Cancer Imaging Archive](https://www.cancerimagingarchive.net/) for imaging collections (check anatomical coverage and consent); [Visible Human Project](https://www.nlm.nih.gov/research/visible/visible_human.html) for anatomical reference; [PhysioNet](https://physionet.org/) for physiological data; [PubMed](https://pubmed.ncbi.nlm.nih.gov/) for tissue elastography and force-displacement literature. Search specifically for synchronized indentation force/displacement, cyclic loading, shear-wave elastography, dynamic 4D skin capture and muscle fascicle measurements. Do not claim these portals contain suitable paired data before inspection. Record population, region, loading rate, temperature, in vivo/ex vivo, uncertainty, sampling, units, rights, version and hash. Split by subject and source; no leakage. Bath alone cannot identify tissue material parameters. Use inverse calibration only with identifiable parameters and independent validation.

## Hybrid UE5.9 execution

1. Baseline skinning and pose correctives for ordinary articulation; preserve surface identity.
2. Passive local volumetric simulation for contact and soft tissue lag using existing AnatomyFleshRig/Newton/XPBD experiments.
3. Offline high fidelity reference for active muscles and complex interfaces; train ML Deformer only on aligned, validated targets and held-out poses.
4. Compose deformations explicitly: skeletal base -> corrective or learned residual -> physical residual where supported -> GS/mesh transport. Avoid double-counting deformation; define rest frame and residual ownership. Validate contact after composition.
5. Mechanical LOD independent of visual density. Use fixed precomputed regional proxies first; adaptive refinement only after state transfer, mass/energy continuity and binding validation. Maintain stable transitions, last valid state and diagnostics.
6. Runtime selection by asset capabilities, user preset, solver support and measured budget. No silent downgrade. Static/unlit fallback when rig/bindings invalid. Preserve UV0, covariance and PBR tangent frames. No reconstruction ML inside UE.
7. Qualification: CPU reference, GPU, real data, UE replay, native interaction, Quest 3 stereo. Measure frame time, peak total VRAM, transfers, solver steps and latency on RTX 4090 24 GB. No claimed real-time performance yet.

No new datasets downloaded, external sources independently verified, or runtime changes in this supplement.
