# Dev11.1 — Staged Generate and GS handoff

## Goal
Each reconstruction stage is independently generated and produces a versioned GS snapshot in LichtFeld. A successful new result becomes visible; the previous GS becomes hidden. A failed calculation or failed import never destroys or hides the current valid GS.

## Stage buttons
1. `Generate SHARP native` — forces the native SHARP PLY path.
2. `Generate DP2 -> Direct GS` — runs DP2 followed by the Direct GS initializer, without loading SHARP in the reconstruction phase.
3. `Generate selected method` — runs the currently selected reconstruction mode, including SHARP + DP2 when `enhanced` is selected.

The buttons use a frozen job configuration. Changing UI settings while a worker is running is prevented as before.

## VRAM handoff
Sharp2's controller runs DP2 and SHARP phases in isolated subprocesses. For enhanced reconstruction the depth subprocess exits before the SHARP subprocess starts; the controller process then exits before the panel imports the final PLY. Process termination destroys that worker's CUDA context and releases its model allocations independently of LichtFeld.

The panel does not call `torch.cuda.empty_cache()` in the LichtFeld host. That would target the wrong CUDA process and would not release another process's allocations. The safe synchronization point is worker termination.

## GS snapshots
`scene_snapshots.py` implements disk-backed snapshots:

- load the new PLY into a temporary hidden scene node;
- if import succeeds, rename it to a unique snapshot node;
- hide the previously active GS;
- reveal the new GS;
- keep at most one previous GS hidden in the live scene by default;
- remove older nodes from the live scene while retaining their PLY paths on disk;
- reload a cold snapshot automatically when `Previous GS` requires it.

This avoids unlimited accumulation of Gaussian payloads in the live scene. Visibility alone is not treated as proof that a hidden GS no longer consumes GPU memory.

## Failure semantics
- inference failure: active GS unchanged;
- incomplete PLY: active GS unchanged;
- LichtFeld import failure: temporary node removed, active GS unchanged;
- rollback load failure: active GS unchanged;
- source/job outputs remain immutable on disk.

## Validation performed
CPU unit tests cover snapshot switching, failure preservation, warm-history compaction and cold reload. Full repository regression must remain green. Native RTX 4090/LichtFeld validation is still required for actual host VRAM measurements and large-GS import behavior.
