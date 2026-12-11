# Sharp2 Dev10.2 — Runtime Core

This revision consolidates expensive external stages before multiview fusion.

## Generation cache

`generator_bridge.py` now supports an immutable content-addressed cache:

```powershell
python generator_bridge.py `
  --workflow Q:\workflows\orbit_api.json `
  --bindings Q:\workflows\orbit_bindings.json `
  --input-image Q:\Inputs\SubjectB\portrait_b_full.jpg `
  --output Q:\GS_Tools\Sharp2\generated\orbit `
  --cache Q:\GS_Tools\Sharp2\cache\generation `
  --cache-fingerprint "comfy-h3-orbit:<MODEL_OR_WORKFLOW_REVISION>" `
  --runtime-graph Q:\GS_Tools\Sharp2\runs\scene-graph.json `
  --set seed=12345 --set frames=73 --set orbit_strength=1.0
```

The key includes the input image SHA-256, canonical workflow, bindings, values and the explicit runtime fingerprint. Sharp2 intentionally refuses cache use without an explicit fingerprint because a Comfy workflow contains model filenames, not immutable model-weight hashes.

## Persistent VGGT-Omega worker

The worker follows the official `facebookresearch/vggt-omega` inference API and keeps `VGGTOmega` resident between calls.

```powershell
python vggt_worker.py --checkpoint Q:\Models\VGGT-Omega-1B-512\model.pt --port 8790
python vggt_bridge.py --check
python vggt_bridge.py Q:\scene\anchor.png Q:\scene\frame_001.png --output Q:\scene\vggt
```

Outputs:

- `vggt_geometry.npz`: extrinsics, intrinsics, depth and depth confidence.
- `vggt_cameras.json`: camera arrays, checkpoint SHA-256 and measured worker timing/peak CUDA allocator metrics.

The worker binds to localhost only by default and serializes inference with a lock. It does not expose a remote upload API.

## Runtime graph and telemetry

`runtime_graph.py` records stage key, dependencies, cache state, metrics and outputs atomically. `telemetry.py` records wall time, optional RSS and optional CUDA allocator peaks without initializing CUDA only for measurement.

## Not yet implemented

- No automatic Comfy workflow-node discovery.
- No real RTX 4090 VGGT benchmark has been run in this environment.
- No RoMa-Omega inference yet.
- No Gaussian fusion is enabled from generated views.
- No automatic GPU residency scheduler yet; Comfy and VGGT remain independently managed services.
