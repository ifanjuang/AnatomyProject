# dev14.16 — candidate neighborhood and lineage

`gaussian_neighborhood.neighborhood` streams directed candidate edges in batches. Each known native layer gets a separate Euclidean cKDTree shortlist; pooled SPD covariance supplies a symmetric Mahalanobis filter. Relation codes: -1 unknown, 0 same layer, 1 different layer. Distances are dimensionless squared distances. No surface connectivity or physical binding is implied. Shortlisting is approximate: elongated splats outside the Euclidean shortlist can be missed; ties may vary. Candidate count scales with number of layers; this is a CPU reference, not a GPU production index. No runtime engine integration.

`root_ids` and `child_ids` provide asset-local uint64 allocation and explicit parent IDs. Persist IDs and allocator high-water mark with the asset; IDs are not globally unique and cannot be reconstructed after reordering. No serialization or LOD renderer yet. Existing PLY and reconstruction behavior unchanged.

Version metadata corrected (previous archive retained dev14.14 metadata). Tests: see TEST_RESULTS_DEV14_16.txt.
