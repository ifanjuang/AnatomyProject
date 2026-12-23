# Sharp2 Dev14.23.7G.1D.8 — Master Asset and canonical UV contract

Base: 4a75232 (7G.1D.7). Additive experimental stage. See [FIDELITY-ATLAS-ROADMAP.md](../../FIDELITY-ATLAS-ROADMAP.md) for the architecture decisions, UV0/UV1/UV2, HD UDIM layout, invisible-region completion, source priorities and UE qualification gates. No third-party source code or model weights imported. No remote viewer changes.

## Implemented

- `master_asset.py`: build and verify a deterministic master manifest around a validated SPTEX001 export. The PLY is kept byte-identical. Fixed resource names, payload size and SHA-256, exact row count, camera frames, photo support and status are explicit. UV0 available; UV1 not bound; UV2 not built. Output staged and checked before rename. `verify` checks the manifest against the payload; not a digital signature, full SPTEX semantic revalidation or security audit for untrusted files.
- `canonical_uv_reference.py`: CPU reference for explicit, already-verified triangle bindings. Per-face-corner UVs, barycentric position, local UV Jacobian and handedness; fail closed on degenerate geometry/UVs or invalid tangent frames. No automatic face assignment, MHR fit, atlas baking or texture completion.
- `test_master_asset.py`, `test_canonical_uv_reference.py`: corruption, wrong manifest declarations, exact PLY, seam/mirror and rigid-pose regressions.

## Run (Windows, existing Sharp2 worker)

```powershell
cd Q:\GS_Tools\Sharp2
$worker = "$PWD\.sharp2-worker-py313\Scripts\python.exe"
# $photoUvOutput is the completed output from qualify_photo_uv.py, not a PLY alone.
& $worker .\master_asset.py build $photoUvOutput "$photoUvOutput-master"
& $worker .\master_asset.py verify "$photoUvOutput-master"
& $worker -m pytest -q test_master_asset.py test_canonical_uv_reference.py test_ue_texture_exchange.py test_photo_uv.py
```

The directory contains `master.json` and `runtime/{surface.ply,texture.sptx,texture.json}`. This is a subject-only diagnostic asset, not a merged full SHARP scene. Existing SPTEX v1 and PLY consumers remain unchanged. No UV1, UV2, generic textures, new unseen geometry or material lighting are activated. The new roadmap documents the intended later schema, not implemented fields.

## Next dependency gates

1. Qualify UV0 import/shader in the UE5.9 Preview 2 lab, reusing merged viewer PR #47's PackedToSource, not a second independent permutation. Bind cache and GPU ticket to both geometry and texture. Native compile and stereo still pending.
2. Inventory exact pinned MHR topology, LOD, face-corner UV charts and licensed maps; align to observed Sapiens2 surface and validate correspondences before any UV1 assignment.
3. Bake observed textures with explicit visibility and provenance, generate UV2/UDIM only from valid mappings, then benchmark deterministic completion and external methods. Never invent texture support in UV0.
