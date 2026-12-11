# StableSplat Asset v1 — native SHARP pilot

Normative JSON structure: `asset-v1.schema.json`; reference semantic validator: `../vr_asset.py`. This is a handoff, not a new renderer format. The existing native SHARP PLY 1.5.0 (binary little-endian, SH0) is unchanged. The manifest is published only for an accepted Enhanced topology result. The old PLY can be opened in an existing viewer without this manifest. Sidecar-aware Unity and Unreal importers are not implemented or qualified here.

## Identity and conventions

- Geometry coordinates: right/down/forward (RDF), native reference-camera metres as estimated or user-scaled; no survey-grade accuracy claim. SHARP camera extrinsic must be identity, centered focal and image dimensions must agree with the PLY. Native pixel centers are half-integer; do not subtract 0.5 twice.
- PLY: log scales (natural log), opacity logits, WXYZ unit quaternions, degree-zero sRGB DC (`rgb = 0.5 + 0.28209479177387814 * dc`). The optimizer uses linear RGB, not the PLY representation. A consumer must not apply gamma twice.
- IDs: raw contiguous little-endian unsigned 64-bit, one per vertex row, exact count, unique. `(asset_id, id)` is the identity scope. IDs are not asserted persistent across independent revisions, runs or frames. UUID changes on each publication. `source_sha256` links the source PLY but is not an identity namespace. A future lineage contract must explicitly represent parent and child relationships across revisions.
- All referenced files are adjacent to the manifest. Exact byte lengths and SHA-256 are checked. No absolute paths, traversal, symlinks or URLs. A hash checks bytes, not trusted authorship; open packages from trusted sources. A consumer should enforce platform memory budgets before allocation and import the same immutable bytes it validated.
- Optional normals NPZ reuses the existing evidence export; identity and PLY hash are checked. NaN means unavailable, not zero normal; external normals can be unavailable even on otherwise valid samples. Do not treat an observation as a mechanical binding. Runtime importers may ignore the entire optional normals member for static rendering; no NPZ decoder required on headset.

## Viewer integration

Keep the original PLY importer and its coordinate conversion. Unity/Unreal adapters must qualify a known camera, unit scale and color with a synthetic asymmetric fixture; do not apply a second axis transform. If the loader permutes vertices, record `packed_to_source[j]` (source row for packed row j) during actual packing; `packed_id[j] = source_id[packed_to_source[j]]`. Reject non-bijective mappings. Sorting draw indices is not a storage permutation. Do not use this full-permutation contract for pruning or LOD; a later version must declare lineage and mapping explicitly. Do not activate bindings based on an ID alone. The fixture uses deliberately non-contiguous IDs [12,42,99].

Viewer references reviewed at `ifanjuang/Splatviewer_VR` commit `6f5727534f68aa2a79bc998b62e42f785e390557`: `package/Runtime/GaussianSplatAsset.cs`, `projects/Splatviewer_UE/Plugins/SplatDeformationLab/README.md`, `.../Public/SplatViewFrame.h`. The latter requires verified source/packed geometry, immutable generation and view-family state. No changes to these renderer paths in this release.

Upstream research: Niantic SPZ `src/cc/splat-types.h` and `load-spz.h` distinguish coordinate systems and compressed layout; Khronos `KHR_gaussian_splatting` specifies scale/rotation and node transforms. We retain a PLY sidecar v1 rather than duplicate either compression/geometry standard. SPZ mapping, glTF, LOD, physical bindings, sequence IDs, native viewer tests and cross-revision provenance are deferred. No upstream code copied.

## Usage

After `run.ps1 ... --quality enhanced --enhanced-topology`, inspect `topology_refinement.json`. `vr_asset` points to the manifest or null; `vr_asset_error` reports a handoff failure independently of accepted reconstruction. Copy the manifest and all referenced files together to a portable folder. Validate with `python vr_asset.py PATH/000000.asset.json`. Open its referenced PLY in the current Splatviewer_VR. No claim that the viewer reads sidecars today.
