# Runtime2 — Reliability hotfix

Based on Runtime1. Semantic cache failures no longer abort the main pipeline; invalid entries are quarantined on publication. Only full 40-character hexadecimal model revisions enable persistent semantic caching. Restored files are verified again before replacement. Malformed manifests are rejected. Quarantine directories are retained for diagnosis; concurrent publication is best effort, not a distributed lock.

Advanced Direct GS uses a conservative projected bounding rectangle of a 3-sigma sphere to reject candidates crossing subject, depth edges, image bounds or near/far clipping. Gaussian support is mathematically infinite; this is a finite envelope, not an absolute guarantee. No arbitrary 3D clipping volume is implemented. Exact duplicate pruning is disabled because it changes accumulated opacity. Existing background records remain unchanged.

117 CPU tests passed. GPU, Windows and LichtFeld untested. Global dependency scheduler, persistent model workers, shared geometry context, hybrid fusion and iterative gsplat remain pending. No new dependencies or tiled inference.
