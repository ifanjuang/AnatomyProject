# Local UE packaged build registry

The existing RendererCandidates.json and PrepareRenderer.ps1 pin and stage
source builds separately. This registry handles the next boundary: locally
prepared packaged executables. It never downloads, executes, replaces or
deletes a build. Register each version in its own immutable directory, with
logs, Saved data and caches redirected outside that directory. The inventory
covers every file; runtime writes invalidate verification. Keep the registry
outside the registered build directories.

Example (PowerShell; substitute actual full commit hashes and paths):

    python tools/unreal/physics/renderer_version_store.py --registry Q:/GS/versions.json register ue-a Q:/GS/builds/ue-a Splatviewer.exe --renderer guwinston --upstream <40hex> --viewer <40hex> --engine "5.9 Preview" --feature async_ply
    python tools/unreal/physics/renderer_version_store.py --registry Q:/GS/versions.json verify ue-a
    python tools/unreal/physics/renderer_version_store.py --registry Q:/GS/versions.json activate ue-a
    python tools/unreal/physics/renderer_version_store.py --registry Q:/GS/versions.json list
    python tools/unreal/physics/renderer_version_store.py --registry Q:/GS/versions.json rollback

Activation changes only a local pointer after complete SHA256 inventory
verification. Rollback re-verifies the previous build. Registration is
explicitly unqualified: declared commits and features are operator-provided,
not proof of provenance, authenticity, native compatibility or performance.
Use trusted binaries only. No automatic release discovery, download,
signature verification, packaging, UI or launch integration in this step.
The CLI serializes operations with an exclusive lock; if an operation crashes,
inspect and remove its stale lock manually only after ensuring no writer
remains. Atomic replace protects the previous registry from partial writes.
This is a local single-user workflow, not a hostile filesystem security
boundary. Future releases can add a signed release manifest and capability
handshake before automatic activation.

The experimental prepared disk cache can be declared with
`--feature prepared_disk_cache` alongside `--feature async_ply`. Its
default user-settings storage is external to registered builds; use an
external absolute directory for any explicit override.

CPU regression: test_renderer_version_store.py. No native build needed.
