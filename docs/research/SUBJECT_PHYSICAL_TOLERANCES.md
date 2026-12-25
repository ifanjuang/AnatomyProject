# Subject-specific physical tolerance profiles

Supplement to SIMULATION_SAFETY_ENVELOPE.md. Proposal, not validated clinical limits or runtime implementation.

Separate physiological response envelopes (subject, tissue, region, pose, activation, loading rate and duration), geometric error budgets (local thickness, mesh resolution, clearance, measurement uncertainty), and hard numerical validity (finite state, positive rest volumes, no accepted inversions, valid covariance). Subject overrides cannot relax hard validity. Numerical convergence tolerances depend on solver and scale, not biological softness.

## Profile contract
Versioned subject ID, anatomy/scale/topology hashes, stature, mass, measured circumferences, optional body composition, region/side, compartment, thickness, density, constitutive law and parameters with SI units, activation, joint range, load conditions, source/provenance (measured/inferred/atlas/manual/unknown), uncertainty, calibration date and validity range. Keep baseline and overrides separately. No inference of clinical safety or pain thresholds from mesh or body composition. No personal data in Git.

## Tolerance hierarchy
Solver hard constraints -> validated solver/LOD envelope -> material and region priors -> subject calibration -> pose/load-specific envelope. Apply intersection of admissible ranges; conflicting or unknown inputs require conservative qualified fallback or reject, not silent expansion. Left/right independent when evidence supports it. A1 inferred profiles use conservative priors; A2 compartment estimates refine geometry; A3 measured data can refine only supported quantities. No automatic claim of personalized mechanics from imaging alone.

Candidate penetration budget p_max = min(alpha*h, beta*t, absolute_region_cap), with h local element length, t local tissue thickness, coefficients calibrated per solver/region; separate contact margin from residual penetration. Illustrative alpha=0.15, beta=0.05, cap=1 mm, h=4 mm, t=3 mm yields 0.15 mm; h=4 mm, t=20 mm yields 0.6 mm. These are numerical hypotheses, not physiological tolerances. Measurement uncertainty reported separately; do not inflate penetration budget to hide poor resolution. If resolution cannot meet budget, refine or disable contact qualification.

Subject response envelope: displacement under specified force/area/rate, local J for nearly incompressible compartments, principal stretches, relaxation time, phase lag, joint ROM, attachment residuals and contact force. Calibrate with independent force-displacement and dynamic surface data; Bath provides motion/GRF not direct tissue stiffness. Use uncertainty intervals and held-out trials; no universal subject-specific maximum strain or pressure inferred from appearance.

## UI and experiments
Atelier v3 subject profile, automatic prior + manual overrides, provenance/confidence, per-region/tissue tolerance inspection; UE inspector read-only hard gates and supported runtime controls. Expert cannot bypass hard gates. Show requested/effective values and reason for rejection. Persist versioned presets and experiment manifest; invalidate calibration when scale, topology, constitutive model or relevant anatomy changes. Test same load across subjects, same subject across poses, asymmetric cases, thin tissues, parameter extremes, uncertainty and conflicting bounds. Compare CPU/GPU/UE/VR separately. Do not equate simulation envelope with real human injury limits. No implementation or tests in this document.
