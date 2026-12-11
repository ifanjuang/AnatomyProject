# Binding compiler reference
Source-local SI; supplied conforming tetrahedral mesh and explicit compartment labels.
Research gate: libigl in_element/AABB (https://libigl.github.io/tutorial/) is a candidate for batched native location on existing tetrahedra. SciPy Delaunay.find_simplex is tied to its triangulation; do not rebuild anatomical connectivity just for localization. Newton visual mesh bindings accept supplied parent and barycentric weights (https://newton-physics.github.io/newton/stable/guide/visualization.html). No external dependency added except existing NumPy lab dependency. The Python BVH is a correctness reference, not a production throughput claim.

The affine mode bounds the probability of leaving the owning tetrahedron by summing four marginal Gaussian half-space crossing probabilities. Plane mode requires a face-adjacent same-compartment pair and sums the six exterior-face crossing probabilities. The union bound is conservative even for a nonconvex pair: a point outside the pair fails an exterior half-space of the tetrahedron on its side of the common plane. This is a probability-mass bound in exact arithmetic, not a bound on moment, rendering or contact error. Default epsilon=0.001 is experimental; finite precision and extreme covariance cases require further qualification.
Complex, unbound and ambiguous choices are explicit and must not silently extrapolate. The compiler detects duplicate/inverted elements, nonmanifold faces and overlapping face neighbors, but does not certify all global intersections or topology. Same compartment is necessary, not sufficient, for a correct anatomical association.

CPU qualification: Python/NumPy 2.3.5, 11 tests passed via python -m unittest -v test_binding_compiler. Git blobs verified against tested local files:
- binding_compiler.py d4b2cbb6425225225b944adc6bdcd8d5ad9af080
- test_binding_compiler.py 04a80e692434dba11470788267872b7b154ad027
Initial anisotropy test wrongly expected a very elongated Gaussian to fit within the pair; corrected test distinguishes moderate elongation (plane) from excessive elongation (complex). No GPU benchmark or full combined suite executed.

Next gates: batch location against native libigl or Warp, global mesh validation, stable asset generation/ordering, actual plane coefficient compilation using face geometry, complex/surface fallback, packed buffers and end-to-end rendering. This classifier does not yet write gsphys caches or bind a live Unreal renderer.
