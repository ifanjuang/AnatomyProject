# Dev14.23.6B — aligned multi-source geometry evidence

Scope: StableSplat / Sharp2 only. Base candidate 3e9dea8 (MoGe-3 native adapter), previous qualified main 1985ad7. No viewer changes. Reuses the source audit in DEV14_23_6A* (see research report in repository), no new external source copied or installed.

## Implementation

`geometry_evidence.DepthObservation` requires explicit aligned axial camera Z in metres, native-to-reference alignment already performed, caller-attested reprojection, matching integer-center camera matrix and RGB SHA-256, revision and correlated model family. A tensor plus its attestation is not a cryptographic proof of its provenance or metric correctness; upstream adapters must check real artifacts. One representative per family (the caller must classify correlation), up to four additional observations against the reference. Do not feed the reference itself as another vote. Missing data are not contrary evidence. Global spatial log-scale agreement and dense local admission reuse `cross_source.depth_agreement` and `local_admission.depth_admission` with their existing conservative support requirements; globally rejected observations are reported but not fused. A locally rejected, valid sample in a globally compatible source blocks another admitted proposal at that pixel. The spread between admitted relative log-depth corrections rejects inconsistent candidates above 0.08 log units by default (about 8.3% ratio). This is a conservative experimental threshold, not calibrated on photographs. Masks are support, not probabilities.

`collect` produces a candidate anchor in original metric-reference scale, a bounded heuristic mean admission weight, raw pre-conflict source counts and bitmask, intersource spread (NaN for fewer than two observations), conflicts, local rejection flags and horizontal/vertical graph edge masks. Identical extra observations do not increase maximum strength. Streaming reductions avoid stacking all source maps, though input maps and intermediate full grids still cost memory. Invalid reference pixels are preserved, not filled. Graph cuts stop smoothing between different participating source sets, locally blocked pixels and admitted source jumps even if the fused anchor hides a jump. Existing reference and fused-depth jump cuts remain in force.

`propose` optionally accepts one explicitly aligned `NormalObservation`. The existing dense normal stencil tests corroborate it against the reference or admitted depth anchor; this is not independent validation. Normals are excluded at unsupported or conflicting depth pixels and grazing rays. Solver-facing plane constraints are normalized and oriented towards the camera, not exported as world or physical normals. Normals from a correlated model family do not add a depth vote. Multiple normal heads and true multi-band geometry are deferred. The existing `robust_fusion.solve` accepts optional boolean `edge_mask`; its default single-source call path is unchanged. The screened solver returns a numerical candidate or original depth on insufficient support/nonconvergence. No Gaussian geometry is modified by this API. No automatic CLI activation, no transport, no native model inference, no Enhanced guard removal and no viewer changes.

## Example API

```python
from geometry_evidence import DepthObservation, NormalObservation, propose
# All arrays must be already aligned to the same reference RGB/K; torch FP32/64.
# Upstream validation must actually have run before projection_validated=True.
# obs = DepthObservation(source_id, family, revision, rgb_sha256, K, z, support, True)
# candidate, evidence, report = propose(dp2_z, K, rgb_sha256, [obs1, obs2], normal=optional_normal)
```

## Verification

CPU torch 2.10.0+cpu, CUDA unavailable. `OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2 python -m pytest -q test_geometry_evidence.py test_moge3_adapter.py test_cross_source.py test_local_admission.py test_robust_fusion.py test_graph_multigrid.py test_geometry_sampler.py test_source_adapters.py`: 68 passed, 6 skipped in 6.80 s. Full suite same environment `python -m pytest -q`: 641 passed, 24 skipped in 35.58 s, exit 0. Includes tests for scale normalization, no vote amplification, missing data, contradictory evidence, provenance, source order, camera mismatch, graph cuts, hidden source jump, normal constraints and fallback. CUDA parity test skipped. Full suite includes the 6A adapter; no native inference, UHD memory benchmark, Windows, CUDA, or remote merge. The graphical tests need an independent display; see test skip reasons in suite. No claim that these weights are empirically calibrated or that novel-view geometry is correct.

## Next

Bind this candidate to actual native provider artifacts with exact image/grid/scale metadata. Compare against single-source SAPIENS and existing DP2/SHARP baseline. Connect the existing guarded transport and independent rendered R0/R1/R2 gates before enabling Enhanced multisource. Never remove the existing guard without native and synthetic regression. Preserve source/normal provenance and explicit family selection. Prior audit identifies MoGe-3 and ACD-GS as promising; no full model/renderer replacement or external research code vendored.
