# Sharp2 Dev11.5 — Guarded SplatReg + final REFINE candidate

## Decision

SplatReg does **not** replace Depth Pro 2, VGGT-Omega or RoMa-Omega. Sharp2 keeps the current hierarchy:

1. DP2 provides metric depth.
2. VGGT-Omega provides the common global camera frame.
3. RoMa-Omega supplies independent dense pair evidence and the metric translation solve.
4. Local per-view GS files can then be checked/refined by SplatReg.
5. LichtFeld remains the multiview Gaussian optimizer.
6. REFINE is only a final optional pruning candidate after LichtFeld training.

## SplatReg policy

`splatreg_refine.py` requires an already accepted `pose_scale.py` report. The initial candidate-to-anchor transform therefore comes from DP2 + RoMa + VGGT, not from SplatReg's own global initializer.

The default is `SE(3)`. Sharp2 does not let SplatReg change the trusted metric scene scale during normal few-view reconstruction. `Sim(3)` exists only as an explicit experimental mode and is rejected if its scale correction moves materially away from the metric prior.

A SplatReg result is accepted only if all of these conditions hold:

- solver converged;
- result is not marked ambiguous;
- covariance exists, is finite and positive-semidefinite;
- correction from the DP2/RoMa initial pose is small;
- symmetric held-out nearest-neighbour geometry does not regress in the median or p90 tail;
- SE(3) does not acquire an unintended scale term.

The local held-out score is a guard only. It is not treated as a probability or as ground truth.

`multiview_splatreg.py` augments an existing RoMa edge manifest. Missing local GS or missing metric pose reports are recorded as `skipped`, not as a rejection. If SplatReg actually runs and rejects a pair, `multiview_graph.py` treats that as an explicit veto for that edge.

## REFINE policy

REFINE is not used during reconstruction or before LichtFeld optimization. `refine_prune_adapter.py` calls the pinned upstream script as a final post-process only.

The upstream implementation writes a vertex-only PLY. Sharp2 therefore restores every non-vertex element from the original PLY and verifies that the complete Gaussian vertex schema is unchanged before publishing a candidate.

A REFINE result is never auto-promoted solely from its analytical importance score. The generated PLY is marked `quality_gate_required=true`; render comparison on the original/source cameras must pass before the new snapshot may replace the active final GS.

Recommended first benchmark levels are 10%, 20% and 30% pruning. 50%+ remains an explicit stress test, not a default.

## Pinned upstream revisions

- SplatReg: `343e298ac766540a0bc92e7a27b380b9eba4a695`
- REFINE: `9704c7474155811770806aadc1062036579b7516`

Both are kept outside LichtFeld's Python environment. SplatReg is installed in `.sharp2-worker`; REFINE is executed from its pinned source with the worker Python.
