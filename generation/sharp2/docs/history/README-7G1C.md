# Sharp2 Dev14.23.7G.1C — anatomy-first relief diagnostic

Incremental local qualification candidate on top of 7G.1B (`3c4101a`). No renderer, SHARP weights, CUDA profile or existing reconstruction is changed. The host metadata allows Python 3.12 again; the existing 3.13 Sharp2 worker remains separate. No new dependencies.

## Design

Preserve Sapiens2 visible anatomy. Fit only one relative scale to DP2 if the existing spatial agreement gate accepts; do not make DP2 the low-frequency geometry reference. On valid subject support compute the high-pass component of the log-depth residual via bounded graph diffusion. Do not mix across depth discontinuities or missing support. Default strength 0.5, 16 graph diffusion iterations and maximum absolute log correction 0.015 (about 1.51% relative depth). These are conservative diagnostic settings, not physical frequency bands or a trained confidence model. With external normals, compare axis orientation of perspective-correct normals before and after the proposal, then repeat on the actual clipped candidate. Roll back detail if an affected stencil fails. Missing normals do not establish corroboration. Without normals, results are ablations only. If camera or relative-scale agreement fails, stop rather than force a fit. No MHR shape is blended into the visible face.

## Windows tests, after the existing installation is ready

Use the exact worker executable that created the job. The following is for the worker shown in the previous qualification report (`.sharp2-worker-py313`); change only if intentionally using another verified worker. First run CPU tests:

```powershell
cd Q:\GS_Tools\Sharp2
$worker = "$PWD\.sharp2-worker-py313\Scripts\python.exe"
& $worker -m pytest -q test_anatomy_detail.py test_qualify_anatomy.py test_multiband_fusion.py test_sapiens_guidance.py test_mhr_evidence.py test_layer_role_audit.py test_camera_resolver.py test_audit_pointmap_camera.py test_subject_mask.py
```

A/B test uses existing sealed jobs, not a reconstruction or new PLY. For each of SubjectA auto/physical, SubjectB and composite, use an explicitly matched raw Sapiens pointmap created by `sapiens_hf_export.py` from that job's exact cache PNG, foreground mask, verified axis convention and pinned model revision. Do not guess axes or reuse a pointmap from a different crop without verifying the digest and camera. See README-7G1A.md for the source contract. A rejected camera is a valid diagnostic outcome, not grounds for disabling the gate. If normals are available, supply an explicitly aligned camera-XYZ NPZ with the matching image hash (see normal_input.py). A second run compares with those normals. No MHR or CUDA inference is invoked by this command.

```powershell
$job = 'Q:\GS_Tools\Sharp2\validation_reports\7g-20261209-165029-db6740c4\subject_a_physical_45mm\jobs\20261209-165318-2aecced9'
# Set $raw to the actual verified raw Sapiens NPZ, not a prepared depth map.
$out = "$PWD\validation_reports\anatomy-subject_a-$(Get-Date -Format yyyyMMdd-HHmmss)"
& $worker .\qualify_anatomy.py $job $raw --output $out --device cpu
# Optional --normals $normals (a separate aligned NPZ)
```

Outputs: report.json, camera.json, and when admitted prepared.npz and anatomy/{report.json,maps.npz}. If external normals are supplied, anatomy_external_normals contains a separate candidate. Depth maps are visible axial Z only; the arrays `sapiens`, `dp2`, `hybrid`, `log_detail` and `admitted` have a common processed grid. In particular no increase in spatial resolution occurs yet. Values outside Sapiens subject support are unknown, not background geometry. If the relative-scale gate rejects, the Sapiens result has not been aligned to DP2. All reports explicitly deny publication, independent-view validation and metric validation.

## Next validation gates

1. Keep the unmodified SHARP reference PLY, Grade and coherent transport PLY separate. Render identical calibrated cameras and pivots, compare at 0/±15/±30/±45 degrees. Complete 7G.1B layer audit before modifying SHARP attributes. Compare visible anatomy separately from colour, opacity, occlusions and hair.
2. Qualify actual Sapiens camera and pointmap with SubjectA physical and automatic cameras independently. Assess shape and landmarks, not simply distance to DP2. Crops/composites may violate the centred pinhole camera.
3. Compare Sapiens alone, DP2 alone, the current processed-grid relief ablation and the normal-gated variant. Preserve rejected areas and document disagreements. Obtain actual high-resolution DP2 and Sapiens normals with verified native-grid mapping before adding detail or densification. Upsampling existing maps is not increased measured detail.
4. Test SAM 3D Body separately using its Python 3.11 worker and existing 7G.1B adapter. Use a matching explicit subject mask. Inspect front/back envelopes and visible-depth disagreement; the MHR template is a hypothesis, not individual anatomy or hidden-surface truth. Keep MHR diagnostic until evidence supports inter-layer attachment.
5. Only after these comparisons, qualify candidate SHARP transport using provenance and fixed-camera view/coverage gates. Keep both layers' appearance and ordering unless a local evidence-based modification is qualified. Then consider adaptive densification, not before.

Local CPU tests use synthetic inputs and sealed-file roundtrips. No Windows, model weights, CUDA/VR renderer, actual photos or independent ground truth were exercised here. This local candidate is not a remote update or a validated production preset.
