# Dev14.21.1 — Device-native hybrid transport

Opt-in `--human-method ray-hybrid-torch-transaction` with `--human-fusion screened-guarded`.
The CPU reference (`ray-hybrid-transaction`), similarity transaction (`ray-transaction`) and historical defaults remain available. No change of topology, count, opacity or color.

## Prior work and decision

- NVIDIA 3DGUT, CVPR 2025: https://research.nvidia.com/labs/toronto-ai/3DGUT/ — use sigma points to approximate nonlinear projection; this is not a 3D deformation solver. Our 3D transport and thresholds are independently validated.
- PyTorch3D transformations: https://pytorch3d.readthedocs.io/en/latest/modules/transforms.html — existing batched rotation utilities. Reuse our existing quaternion-to-matrix implementation and a direct largest-column quaternion recovery for 3x3 proper rotations, avoiding a native PyTorch3D dependency. No third-party implementation copied.

## Implementation

`hybrid_transport_torch.py` implements the same positive cubature and analytic derivative as the CPU reference. Source and target raster, valid mask and EDT confidence are uploaded once in their native FP32; batches use FP64 for the derivatives, solve and covariance SVD, and output the original Gaussian dtype. A single batched solve handles all whitened residuals and moment comparisons. Non-finite/failed solves stay rejected. Gaussian tensors remain on their device through proposal and rechecking the finite projected support. Some scalar decisions synchronize the GPU. SciPy constructs the distance transform on CPU; raster metrics are evaluated on CPU; this is not a GPU-only pipeline. FP64 is deliberate for parity, and could be slow on consumer GPUs. No speed claim on CUDA.

`benchmark_hybrid_transport.py` compares transport alone, excluding warp setup, transfers and rasterization. `BENCHMARK_HYBRID_TRANSPORT_CPU.json` records the synthetic run (1k, 10k, 50k Gaussians) on PyTorch 2.10.0 CPU. At 50k, zero status disagreements and maximum relative covariance error approximately 1.50e-7, maximum Euclidean center error approximately 1.20e-7 m; output tensor casting accounts for much of the difference. Covariance comparison is preferable to quaternion component comparison because eigenspaces can have multiple valid orientations. Conditional CUDA parity test skipped without CUDA. All thresholds remain experimental; guard covers only finite 2-sigma support, moment rules are not an error certificate, and ED is a mixed depth diagnostic.

## Reproduction

```
python benchmark_hybrid_transport.py --counts 1000 10000 50000 --device cuda
python -m pytest -q test_hybrid_transport.py test_hybrid_transport_torch.py test_enhanced_transaction.py
```

`benchmark_human.py --transactions` enables all three transaction variants against the shared cached depth baseline. No real model inference, CUDA raster, Windows, UHD or VR testing performed. No new required dependency. No remote GitHub repository was available for Sharp2. Local repository starts from the cumulative Dev14.20.6 archive, not the original remote development history. The supplied Git bundle contains this local history only.

Next: directional split/merge with preservation of moments and post-raster acceptance; validate memory and numerical precision on CUDA before selecting a default. Metric hierarchy and native uncertainty weighting remain outstanding.
