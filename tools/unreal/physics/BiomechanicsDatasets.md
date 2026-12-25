# Biomechanics datasets — Bath pilot

Status: research protocol, not qualified runtime.

## Primary dataset

Carter et al. (2024), Full Body Kinematics and Ground Reaction Forces of Fifty Heterogeneous Runners Completing Treadmill Running at Various Speeds and Gradients.
https://researchdata.bath.ac.uk/1341/
DOI: https://doi.org/10.15125/BATH-01341
CC BY 4.0. 50 participants; optical markers 250 Hz, force plates 1000 Hz, IMU 519 Hz. Synchronous C3D. Walking and running, different slopes and speeds. Running uses the left force plate only; do not assume independent bilateral forces. Marker gaps and IMU sample loss are documented. The number of usable strides must be measured, not assumed to be 80.

Keep archives outside Git. Begin with P002.zip and the marker set, naming convention and participant metadata. Record source URL, archive SHA256, license, trial ID, units, coordinate frame, timestamps, marker validity and force plate calibration. Do not silently fill missing samples.

## Pipeline

1. C3D ingestion in isolated external environment (ezc3d candidate). Preserve native sampling rates and calibration. Validate units, time origin, force vectors, moments, plate geometry and contact intervals.
2. OpenSim / AddBiomechanics: subject scaling from static trial, inverse kinematics, inverse dynamics and optional muscle activation estimates. Report residuals and missing data; activations are inferred, not measured.
3. Map joints to MHR / MetaHuman only with explicit joint axes, rest transforms and Scale Lock. Do not apply ground reaction forces directly to splats.
4. Reuse tissue_field.py, fixed_skeleton.py, nedo_case.py, Newton and XPBD runners, tet_bridge.py and AnatomyFleshRig. Preserve the existing fixed-pose contact protocol as a separate regression.
5. Export time-stamped kinematic targets and optional activation channels. No automatic .sphys activation or schema changes before validation.
6. Compare passive and active tissue models on a thigh/calf running pilot. Measure attachment residuals, volume ratio, inverted elements, surface displacement, phase lag and recovery. Keep external solver replay separate from live UE qualification.

## Complementary sources to evaluate

- AddBiomechanics: https://addbiomechanics.org/download_data.html — processed kinematics and kinetics; verify per-source terms and avoid overlap with Bath in evaluation.
- Dyna: https://dyna.is.tue.mpg.de/ — dynamic surface deformation; check access and license.
- SKEL: https://skel.is.tue.mpg.de/ and OSSO: https://osso.is.tue.mpg.de/ — skeletal anatomical priors, not measured subject anatomy.
- OpenSim: https://opensim.stanford.edu/ — musculoskeletal modeling.

Bath does not provide direct internal tissue geometry or dense dynamic skin displacement. Independent 4D surface and anatomical/material data are required for tissue calibration. Split validation by participant, not adjacent strides. No GPU or UE performance claims until measured.
