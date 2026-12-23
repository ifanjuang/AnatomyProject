# Dev14.18.3 — transaction core pilot

Adds a dependency-free metric gate with immutable original and last accepted
metric snapshots, per-step and cumulative loss limits, mandatory comparison
contract identifier and revision checks. Missing/nonfinite metrics fail closed.
Rejected candidates do not advance the revision. Rules are supplied by the caller;
no uncalibrated thresholds are enabled by default.

This is a metric-state transaction, not a Gaussian buffer transaction. The caller
must isolate candidates, validate geometry, bind the contract ID to actual camera,
mask and raster settings, and publish accepted artifacts using dataset_transaction.
No automatic engine integration, visibility attribution, CUDA verification,
concurrent writer support or persistent journal is claimed. Existing render_metrics
provides RGB, alpha and optional depth diagnostics; visibility and cost remain open.
