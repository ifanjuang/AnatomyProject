# Sharp2 Dev14.23.7G.1D.7 — native texture exchange for UE5

Additive against 64edf9c (7G.1D.6). No third-party code copied. No SHARP geometry or RGB source changes, no background primitive additions. **Independent subject-only diagnostic asset, not a merged full scene or a qualified Unreal importer.**

## Run

From the existing Sharp2 worker, use a completed output of `qualify_photo_uv.py` (with or without the optional DP2 + normal fusion). Keep the original result intact.

```powershell
cd Q:\GS_Tools\Sharp2
$worker = "$PWD\.sharp2-worker-py313\Scripts\python.exe"
& $worker .\export_ue_texture.py $photoUvOutput "$photoUvOutput-ue"
& $worker -m pytest -q test_ue_texture_exchange.py test_photo_uv.py test_anatomy_normal_fusion.py
```

The exporter writes a new directory transactionally: `surface.ply` (identical bytes), `texture.sptx` (binary), `texture.json` (manifest). It verifies input file digests, PLY identity, row-to-projection consistency, quaternion/tangent compatibility, camera grids, strict native support and a conservative footprint guard. No NPZ is required by the consumer. Native RGB bytes are retained exactly at authorized texels; other RGB bytes are zeroed. The original photograph stays in the source UV export. No new interpolation or material estimation. Invalid normal/depth samples are zero, not invented normals.

## Binary SPTEX001 v1 contract

All fields little-endian. No implicit struct padding. Header exactly 216 bytes:

- 8 ASCII bytes `SPTEX001`;
- eight uint32: version=1, header_bytes=216, row_count, photo_h, photo_w, grid_h, grid_w, flags (0=no normals, 1=normals);
- 32 raw bytes SHA-256 of exact `surface.ply`;
- 18 float64: photo K then geometry-grid K, row-major 3x3 each, integer pixel-center convention.

Following blocks in order:

1. `row_count` records, 16 float32 each (64 B): source camera center XYZ, tangent U vector XYZ (one sigma), tangent V vector XYZ (one sigma), normalized photo UV center (2), UV Jacobian row-major (4), sampled affine error in source pixels (1). Normal orientation = normalized cross(U,V). Source-row index is the record's **implicit** zero-based PLY row, not the previous candidate's `source_row` ID. Coordinates use Sharp2 +X right, +Y down, +Z forward. Model-space transformation is not baked.
2. photo H×W×4 uint8, top-left row-major RGBA. RGB is source sRGB; A is binary *texture support*, not Gaussian opacity or soft matting. Never treat A as the compositing opacity.
3. geometry H×W float32 camera Z, zero invalid, in source model's depth units (not certified metric accuracy).
4. optional geometry H×W×3 float32 signed normalized camera XYZ normals, zero invalid. Not a canonical UV normal atlas, not an albedo/material map.

Limits: 2M rows, 32M pixels per raster, dimensions <=16384, binary <=512 MiB. Input limits, not peak memory or VRAM caps. Manifest records SHA-256 of binary and PLY. CPU parser checks structure, bounds, finite values, PLY expected identity/count and binary support; caller must independently verify actual binary SHA against manifest and obtain actual PLY SHA/count. Source is a local trusted export, not a hardened untrusted-file parser. Digest matching is integrity, not a digital signature.

## C++ reference and Unreal integration

`ue_exchange/SplatTextureExchange.h` and `inspect_sptx.cpp` compile with C++17 and no UE headers. The CLI accepts actual PLY SHA and row count; its invocation in tests computes the digest from the PLY itself. The parser uses standard exceptions (standalone reference, not drop-in UE module). `packedRows()` validates a complete packed-to-source bijection and applies it to 64-byte metadata records. Do not recover correspondence from nearest points or assume equal PLY/packed order.

The actual viewer repo `ifanjuang/Splatviewer_VR`, directory `projects/Splatviewer_UE`, was inspected read-only. `GuwinstonRenderer.cpp` uses its prepared compressed payload and async/GPU ticket pathway. Existing documentation explicitly identifies the optional packed-index to source-row permutation from the upstream quantizer; its async path does not necessarily request/retain it. Do not enable a texture path until the exact permutation for the payload is available, verified and persisted. Existing `SplatSourceSha256.h` and manifest integrity mechanisms can be reused after API audit. Keep CPU parsing off the game thread, translate errors to normal UE return values (no project-wide exception enablement), retain previous active frame on rejection. Extend cache identity with `texture.sptx` hash + schema + renderer build + permutation. GPU-ready ticket must cover both primitive and texture uploads, with coherent eviction and fences. No Unity changes.

### Shader acceptance contract (not implemented in this patch)

- For each eye, transform its ray into source model coordinates via the inverse full asset transform (including scale); intersect actual surfel tangent plane, reject grazing or negative intersections. Exact UV = project(source hit, photo K) + half-pixel, normalized by dimensions. No screen-space sticking; use per-eye origin. After deformation, use rest-space local coordinates and appropriate deformation mapping; do not use deformed world position directly as source photo position.
- Strictly check all active RGB taps in binary support, and geometry-grid inverse-depth taps against discontinuity and source hit depth. Invalid samples use existing flat PLY RGB, not background pixels. For initial parity, reproduce existing photo_uv_reference sampling, including its sRGB interpolation then linear-light composition. For production, compare linear-light texture interpolation separately; do not silently change the reference. No unqualified mipmap bleeding or sampling of padded zeros. Add support-aware filtered mips later.
- Signed normals interpreted in source camera frame, transform with inverse transpose for deformation (normalize and align signs against the surface). No normal-based lighting in Photographic HD/Unlit; separate diagnostic lighting mode. No inferred albedo.
- GPU layout should retain exact source rows and map to compressed renderer order. Normal/UV metadata can live in structured buffers; raw RGBA sRGB and depth/normal resources should be uploaded together. Single-eye parity first, then stereo, motion, magnification and shader fallback. Current format carries only independent surface PLY, not a SHARP composite; mixed primitives require explicit types, controlled replacement, and common depth/alpha ordering. Never concatenate subject surface and unmodified whole SHARP scene.

No UE5 compilation, native plugin modification, CUDA/VR runtime test, real portrait qualification, MHR binding or mixed scene rendering performed here. The GPU shader, mask-aware filtering, joint compositing, anatomical mapping and final quality qualification are still subsequent work.
