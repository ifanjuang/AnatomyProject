# Dev10.1 — Generator Bridge (ComfyUI)

This increment adds a standalone, workflow-agnostic generator bridge. It does **not** fuse generated views into the master Gaussian scene.

## Design

- `generator_provider.py`: provider/result contract.
- `comfy_provider.py`: local ComfyUI REST adapter using only Python stdlib HTTP.
- `generator_bridge.py`: CLI.
- `COMFY_BINDINGS.example.json`: explicit mapping from stable Sharp2 parameter names to workflow-specific node/input IDs.

Sharp2 requires a **ComfyUI API-format workflow** (`class_type` + `inputs` per node), not the frontend graph JSON. Node IDs are never hard-coded in Sharp2.

The adapter can upload an input image, patch configured values, POST `/prompt`, poll `/history/{prompt_id}`, discover filename-bearing outputs recursively, and download them through `/view`. It writes `generator-report.json` beside the downloaded artifacts.

## Example

```powershell
python generator_bridge.py `
  --workflow "Q:\workflows\orbit_api.json" `
  --bindings "Q:\workflows\orbit_bindings.json" `
  --input-image "Q:\Inputs\SubjectB\portrait_b_full.jpg" `
  --output "Q:\GS_Tools\Sharp2\generated\orbit-test" `
  --set seed=12345 `
  --set frames=73 `
  --set orbit_strength=1.0 `
  --set "prompt=frozen instant, only the camera moves"
```

Connectivity only:

```powershell
python generator_bridge.py --workflow orbit_api.json --bindings orbit_bindings.json --output . --check
```

## Intentional limits

- No embedded MiniMax/H3 node knowledge; the existing Orbit workflow must be supplied by the user.
- No automatic conversion from Comfy frontend workflow JSON to API format.
- No WebSocket dependency; completion is polled via history for a small, robust dependency surface.
- No automatic model loading/unloading policy yet.
- No VGGT/RoMa validation and no Gaussian fusion in this increment.
- Actual ComfyUI/H3/Orbit execution is not validated in this build environment; tests use a deterministic fake HTTP transport.
