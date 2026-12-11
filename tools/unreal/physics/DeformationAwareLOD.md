# Deformation-aware Gaussian LOD — phase 1

Active viewer development targets Unreal Engine 5 only. Keep the existing
historical viewer unchanged. Offline preparation and asset identity remain
engine-independent; no second active renderer integration is planned.

## Reviewed upstream baselines (2026-12-06)

- PlayCanvas SplatTransform 3.13.1, commit
  6a750f9a468ec3560a86a37d137d4132f6167938:
  src/lib/decimate/merge-stream.ts, moment-match.ts, package.json.
  Groups already retain memberGroup, groupMin, groupOffsets and groupMembers;
  emission is once at group minimum, consumed members are skipped. The
  moment matcher uses area times opacity weights and preserves true opacity
  potentially above 1. Do not silently clamp this into standard PLY sigmoid
  opacity. Export member lineage and preserve mechanical group constraints
  before using this decimator. MIT; no upstream code copied here.
  https://github.com/playcanvas/splat-transform/tree/6a750f9a468ec3560a86a37d137d4132f6167938
- OpenSplat4D 0.3, commit 683db2fdce084aa020ab4cc496bf5ac146881fa6:
  Source/NanoGS/Public/GaussianSplatAsset.h, GaussianClusterTypes.h,
  Shaders/Private/ClusterCulling.usf, CompactSplats.usf.
  Default leaf 128 splats, max 8 children, cluster parent/children IDs,
  appended LOD splats, cluster-level bounds. Shader processes leaves and
  climbs using leaf camera distance; deduplicates selected parent IDs but
  this alone does not establish an exact-cover cut when different leaves
  select different ancestors. Test asymmetric sibling distances and
  stereo views before reuse. Rest bounds must be transported. The asset
  includes fracture-related paths; not evidence of arbitrary GASP transport.
  https://github.com/YuanBaoSMadLab/OpenSplat4D/tree/683db2fdce084aa020ab4cc496bf5ac146881fa6
- Epic native Gaussian Splat Asset, UE5.9 Preview: native import announced.
  https://dev.epicgames.com/community/learning/tutorials/vyPx7/unreal-engine-projections-gaussiennes-dans-l-unreal-engine-5-9-preview
  Engine source, runtime external file loading, stable source mapping and
  mutable GPU deformation path not inspected; no adoption decision.
- Guwinston remains the current RDG reference. No active renderer modified.

## Contract and reference

gaussian_lod_reference.py builds a forest with source IDs (uint64, scoped to
source geometry SHA256), original leaves in source row order, explicit
motion-domain/affine-owner/layer/semantic key, and binary spatial partitions.
Unknown keys are isolated leaves. Different keys never merge. Equal keys
are a caller attestation of identical affine motion, not proof based on
semantic labels alone. Moment weights are fixed positive inputs; no opacity
or SH synthesis. Parent geometric first/second moments are exact mixture
moments in FP64, within floating point precision. Merging and a common
affine transport commute for these moments, not for alpha compositing.

Finite k-sigma bounds enclose the parent and all descendant finite
ellipsoids. Affine AABB transform is conservative for these finite bounds;
not a bound on infinite Gaussian tails or arbitrary non-affine motion.
Reference max 16384 input splats; this is a CPU oracle, not the production
baker or streaming format. Node IDs are hierarchy-local, NOT source IDs.
No persistent IDs fabricated across edits or unrelated video frames.

select_cut takes external qualified projected errors per view and resident
qualified payload flags. +inf rejects coarsening. A force-fine leaf blocks
all ancestors. Traversal selects one disjoint exact cover of all leaves;
no frustum culling or mixed parent/descendant rendering. Missing leaf payload
fails rather than silently dropping coverage. The most demanding eye wins.
No parent can be rendered from these geometric moments alone. A later
adapter must supply qualified photometric payloads and errors. Hard budget,
hysteresis, residency transitions and GPU implementation remain separate.

## Qualification

    python -m unittest discover -s tools/unreal/physics -p test_gaussian_lod_reference.py -v

Next gates:
1. Connect source IDs and exact binding ownership to existing producer /
   pack_gaussian_bindings.py provenance; validate actual source-to-packed
   permutation independently. Do not treat source row alone as persistent
   across a new source hash.
2. Review SplatTransform grouping API and export lineage from a pinned
   adapter, first on static assets; qualify color, opacity, SH, silhouettes
   and view-dependent error with real rendering. Then partition eligible
   merges by mechanical compatibility. Keep originals unchanged.
3. Scale from this oracle to cluster/page-oriented arrays and a compact
   versioned exchange section, with bounds, membership and renderer
   capabilities. No new competing .sphys container in this phase.
4. Implement exact-cover stereo cut and conservative deformed bounds in Unreal RDG;
   compare against oracle. Ensure sort and compaction consume
   the same selected snapshot. Audit actual Epic plugin on local UE5.9.
5. Benchmark 1–10M splats, close-range silhouettes, deformed joints,
   hand interaction, temporal transitions, per-eye rendering, memory,
   streamed residency and frame times on RTX 4090/Quest 3.

No GPU/UE compile or real asset LOD quality benchmark in this phase.

## Source identity and decimator lineage — phase 2

`gaussian_lineage.py` validates the captured packed-to-source permutation and
its inverse, scoped to the exact source SHA-256. It also reproduces the pinned
SplatTransform single-block merge-stream emission order from actual selection
CSR and traversal order, rejects incompatible or unknown mechanical keys and
composes lineage across generations. Six synthetic tests cover these contracts.
The current native Unreal Guwinston mapping remains the starting point. Neither
new native Unreal import code nor a SplatTransform execution hook is shipped in
this phase. The upstream decimate-source.ts has a distinct multiblock plan path
(blockPlanMergeStream); a hook for the single-block mergeStream alone would
not be sufficient for general assets. Do not silently lose lineage or enable
unqualified photometric payloads.
