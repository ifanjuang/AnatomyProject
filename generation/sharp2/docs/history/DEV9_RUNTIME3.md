# Runtime3 — Geometry cache pilot

Adds persistent content-addressed semantic geometry refinement to the actual sharp phase. Enable with --runtime-cache PATH and --semantic normals/sam/both. Keys include depth and selected semantic artifact hashes, focal length, mode, NumPy version and relevant source hashes. Cache failures are nonfatal; malformed optional semantic input falls back to original depth. Phase wall times are logged. Existing worker isolation and subject guards are unchanged. No new dependencies or tiled inference.

119 CPU tests passed, including cache reuse, focal invalidation and malformed semantic input fallback. GPU/Windows/LichtFeld not tested. This is a partial Runtime3 delivery: persistent model workers, full DAG, shared scene maps, SHARP/Direct GS cache and iterative gsplat remain pending. Cache uses file copies and existing best-effort concurrency behavior.
