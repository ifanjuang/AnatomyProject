# Dev11.6 — optional SplatReg orchestration

`multiview_pipeline.py export ... --splats-manifest PATH` runs guarded SplatReg before dataset export. Default behavior is unchanged. Reports are retained in a unique sibling work directory. Relative edge paths are rebased, stale SplatReg decisions cleared, missing local files skipped, and list-form splat manifests supported. RoMa report acceptance is used when the edge lacks an explicit acceptance flag.

This increment is corroboration only: accepted transforms are not yet propagated into global cameras or Gaussian covariances. REFINE promotion and GPU/host validation remain pending.
