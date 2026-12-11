# Runtime4 — Direct GS cache

Optional `--runtime-cache PATH` now caches initial Direct GS PLY, including surface-native. Keys include frame name, depth/RGB/native RGB file SHA-256, focal, metric scale, initial point budget, near/far, sampling, NumPy/Pillow versions and source hashes. Advanced budget and subject mask do not invalidate initial PLY. Native grid metadata is reconstructed on cache hits. Cache failures are nonfatal. Initial PLY remains independent of advanced candidates.

120 CPU tests passed (12.824 s). The new test exercises cache reuse and budget/RGB invalidation with a synthetic generator. No CUDA, Windows or LichtFeld validation. No new dependencies or tiled inference. SHARP cache, shared scene maps, persistent model workers and full dependency scheduler remain pending. Cache uses verified file copies, not zero-copy. Changing clipping still rebuilds initial PLY because clipping is applied during initialization.
