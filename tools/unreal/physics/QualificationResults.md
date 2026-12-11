# Reference qualification — 2026-12-04
Source revision 70f16a78aa36f47fb0ad931cf6acf3ad0fd2d465.
Offline Linux CPU: reconstructed all eight test files and their five imported modules from GitHub source, with Git blob hashes checked against the tree. The direct network clone was unavailable. Corrected test_tissue_field.py assertion from exact equality to assertAlmostEqual (commit f68f70875547876e6761ee44ddcb8c1fbb885c4d). The solver itself was unchanged.
Command: python -m unittest discover -v
Result: 29 tests, 0 failures, 0 errors. 0.400 s on this environment (not a performance benchmark).
Column benchmark (verified blob 23547f93a10b3110a521ccdf1916ba6664368737):
- 4 elements: 0.0020000000000006957 m
- 8 elements: 0.0019999999999994744 m
- 16 elements: 0.002000000814102759 m
Expected: 0.002 m; 1 N; 0.2 m length; area 0.01 m²; E=10000 Pa; dt=1/120 s; 64 iterations; 5 s simulated.
This validates the axial calibration only, not mesh-independent 3D elasticity, contacts, realtime VR or convergence at low iteration counts.
No CUDA, Newton, FreeForm, Unreal or Unity execution performed.

## Integration decision
Reviewed versioned Newton VBD documentation and Kaolin upstream APIs:
- https://newton-physics.github.io/newton/1.8.0/solvers/vbd.html
- https://newton-physics.github.io/newton/1.8.0/solvers/index.html
- https://kaolin.readthedocs.io/en/latest/modules/kaolin.physics.simplicits.html
- https://github.com/nv-tlabs/freeform-eval
Newton has tetrahedral support and particle-body attachments. DAT for rigid-soft contacts requires appropriate configuration and collision pipeline; do not assume enabled by default.
Kaolin already has sampled skinning weights and spatial Jacobians; avoid duplicating its reduced basis or requiring a tetrahedral mesh for RKPM. Exact development revision and callable APIs remain to qualify.
Common output boundary: source-order Gaussian sample IDs, source-local SI coordinates, deformed centers and local deformation gradients F (row-major, column-vector convention), validity mask, simulation step and asset generation. No cross-backend assumptions about internal degrees of freedom. Require finite values and positive determinant; fallback to last valid state or static rest on invalid samples. Covariance transport F Sigma F^T. SH handling and singular-value bounds require separate validation. CPU qualification may use full arrays; production GPU boundary must avoid mandatory CPU readbacks.
No external solver selected yet. Benchmark same physical inputs and comparable outputs, not identical internal discretizations. Record material law differences.
