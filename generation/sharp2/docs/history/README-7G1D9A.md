# Sharp2 Dev14.23.7G.1D.9A — Canonical topology and UV interoperability

Base: 3d52665. Diagnostic only; UV0 and SPTEX001 unchanged. No remote changes.

## Decision (2026-12-09)

There is no universal anatomical UV layout. Keep MHR LOD1 as the candidate rig/attachment space; use versioned SMPL-X UV templates as the primary research interchange for full-body texture providers, and FLAME (or the explicitly named facial topology of each provider) for face specialists. A MHR canonical chart is usable only after its official control-point identity, LOD, face-corner UVs and licensing are verified. Do not equate any two UV layouts merely because both reference a parametric human mesh. Genesis 9 and MetaHuman can be optional licensed material adapters, not required dependencies. Preserve UV0 original image, UV1 canonical chart identity, and UV2 per-subject adaptive UDIM atlas. Do not bake UV0 through multiple lossy intermediates. Each texel retains observed/extrapolated/generic/generated provenance; observed RGB is protected. HD is a sampling capacity, not proof of recovered detail.

## Existing work to reuse

- Meta official MHR conversion: https://github.com/facebookresearch/MHR/tree/main/tools/mhr_smpl_conversion (supports SAM3D outputs and bidirectional SMPL-X/MHR fitting, LOD1; geometry conversion is not automatically texture conversion). Official LOD topology utilities preserve original FBX control-point IDs because render meshes duplicate seam vertices: https://github.com/facebookresearch/MHR/tree/main/web-viewer .
- FastFLAME2SMPLX: https://github.com/hailsong/FastFLAME2SMPLX (barycentric precomputed UV grid, explicit templates and vertex IDs; use only with validated version and license).
- PyTorch3D TexturesUV: https://github.com/facebookresearch/pytorch3d/blob/main/pytorch3d/renderer/mesh/textures.py (independent UV indices; reference for future baking). xatlas/UVAtlas for arbitrary atlas generation; not a canonical semantic correspondence solver.
- IDOL: https://github.com/yiyuzhuang/IDOL and DiGS-Avatar: https://github.com/KLMAV-CUC/DiGS-Avatar for SMPL-X structured human reconstruction. Test against visible evidence, never use generated geometry as truth. SMPLitex uses SMPL, not SMPL-X; a mapping is required.
- AvatarMe++: https://github.com/lattas/avatarme (up to 6K x 4K inferred reflectance maps). MARCUS-Avatar: https://github.com/Luh1124/MARCUS-Avatar (monocular UV PBR, delighting and completion); FFHQ-UV: https://github.com/csbhr/FFHQ-UV (facial texture priors; check exact UV topology, terms and resolution); FaceScape: https://nju-3dv.github.io/projects/FaceScape/ (4K captured texture and displacement dataset). Ultra-high resolution facial texture reconstruction from a single image: https://doi.org/10.26599/CVM.2025.9450488 (native 4K input and maps; public implementation not established in this audit). None has been run here. Generic or synthesized detail is distinct from observed texture.
- Epic UE5.9 docs: https://dev.epicgames.com/documentation/unreal-engine/streaming-virtual-texturing-in-unreal-engine and https://dev.epicgames.com/documentation/unreal-engine/uv-editor-in-unreal-engine . UDIM is supported for mesh materials, including mixed tile resolution and import V flip. This does not certify virtual texture sampling in Guwinston's custom shader. Qualify against exact installed preview, stereo, mip/anisotropic filtering, color space and normal handedness. Start with standard texture resources and explicit tile IDs; retain uncompressed master.

## Implemented

`canonical_topology.match` maps reference face-corner UVs to posed triangle ordering, assuming **externally verified identical geometric control-point IDs**. It accepts permutations and reports winding reversals; rejects differing face sets, duplicates and degenerate UVs. No nearest-neighbor matching, fit, UV overlap/chart qualification, or automatic UV1 activation. Hashes identify ordered topology, unordered face set and reference UV data; they are not proof of shared anatomical identity. NPZ inputs are trusted local research artifacts only.

```powershell
$worker = "$PWD\.sharp2-worker-py313\Scripts\python.exe"
& $worker -m pytest -q test_canonical_topology.py test_canonical_uv_reference.py test_mhr_evidence.py test_master_asset.py test_photo_uv.py
# reference NPZ: faces [F,3], corner_uv [F,3,2], vertex_count scalar int
# posed NPZ: faces [F,3], vertices [V,3], SAME verified control-point namespace
& $worker .\canonical_topology.py canonical-reference.npz posed-mhr.npz --output topology-diagnostic.npz
```

Do not pass a glTF/FBX render mesh whose seam vertices have been duplicated unless a verified mapping restores control-point identity. The real pinned MHR FBX assets and actual UV charts have not yet been tested. A matching face set cannot certify scale, pose, anatomical identity, or fit.

## Next

1. Inventory actual official MHR LOD1 asset and SAM3D export, extract face-corner UV with a trusted FBX tool; check exact identity and winding. Keep topology-dependent texture bindings inactive until verified.
2. Evaluate official MHR/SMPL-X conversion and FastFLAME2SMPLX using licensed local assets, compute residuals per anatomical region and test seam/round-trip texture error. Never assign cross-topology correspondence from a matching vertex count.
3. Align MHR to Sapiens2 visible geometry conservatively; audit projection, normals, segmentation and occlusion. Preserve the individual surface as a separate representation.
4. Inverse bake UV0 to UV1 with depth/visibility checks and explicit holes, then UV2 UDIM from reliable source footprints. Reproject native pixels directly to final atlas, no repeated resampling. Use protected observed mask and region-aware seam blending only on unobserved side.
5. Benchmark deterministic color adaptation, symmetry and generative UV completion on held-out views. Add HD maps as separate assets and confidence layers, not modifications to native photo. No background densification.
