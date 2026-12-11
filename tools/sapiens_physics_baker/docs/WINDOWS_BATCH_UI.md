# Windows Batch UI — Human Asset Baker

## Status

A functional PySide6 frontend is implemented.

Current capabilities:
- add images;
- add folders;
- add recursive folders;
- add videos;
- queue aggregation;
- Sapiens vs ml-sharp geometry choice;
- optional Depth Pro 2 + model size;
- Sapiens Matting / Normal controls;
- optional Sapiens Pointmap auxiliary for ml-sharp;
- known-height calibration for still images;
- structural-body / Physics toggles for still images;
- optional Marigold Depth / Normal / Albedo;
- DP2 video window/overlap controls;
- provider-path diagnostics without loading models;
- provider/task progress events;
- VRAM events when providers expose them;
- full-log copy;
- output-folder opening;
- cache-based retry;
- Windows process-tree cancellation.

Not implemented in the UI yet:
- integrated 3D Appearance preview;
- raw-vs-stabilized video player;
- per-item Advanced overrides;
- pause-after-current;
- unseen appearance completion controls.

See `WINDOWS_UI_RUN.md` for launch/packaging.

## Architecture

The UI remains ML-free.

It:
- creates a `humanasset.batch.v1` job;
- launches the console batch engine;
- parses `SPHYSICS_EVENT=` progress;
- never imports Torch/CUDA;
- never loads provider checkpoints.

Providers stay in isolated environments.

## Main workflow

    +----------------------------------------------------------------+
    | Human Asset Baker                                              |
    +----------------------------------------------------------------+
    | Base config JSON                         [Diagnostics]          |
    | Output root                                                   |
    |                                                                |
    | [Add Files] [Add Folder] [Recursive] [Add Video]               |
    |                                                                |
    | Queue                                                          |
    | Input | Type | Geometry | DP2 | Physics | Status | % | Output |
    |                                                                |
    | Geometry                  Scale / Structure                    |
    | [Sapiens | ml-sharp]      [ ] Known height [178.0] cm         |
    | [ ] Depth Pro 2           [ ] Complete body                   |
    | DP2 [S|B|L|H+]            [ ] Physics                         |
    | [x] Matte                                                      |
    | [x] Segmentation          Render layers                       |
    | [x] Sapiens Normal        [ ] Marigold Depth                  |
    | [ ] Auxiliary Pointmap    [ ] Marigold Normal                 |
    |                           [ ] Marigold Albedo                  |
    |                                                                |
    | Video: DP2 window [16] overlap [4]                             |
    |                                                                |
    | [Start Queue] [Cancel] [Retry Failed]                          |
    | [Copy Full Log] [Open Output]                                  |
    +----------------------------------------------------------------+

Pose remains `Auto`; it is not a permanent UI checkbox.

## Geometry rules

Primary visual geometry:
- Sapiens Pointmap;
- or native ml-sharp GS.

Depth Pro 2 is optional for both.

The UI does not convert ml-sharp permanently to mesh.

Physics + ml-sharp requires either:
- Depth Pro 2;
- or auxiliary Sapiens Pointmap.

The UI rejects the invalid combination before launch.

## Batch scheduling

Heavy work is provider-major where possible:

    Sapiens Seg        -> pending compatible items -> unload
    Sapiens Matte      -> pending compatible items -> unload
    Sapiens Pointmap   -> pending compatible items -> unload
    Sapiens Normal     -> pending compatible items -> unload
    ml-sharp           -> pending compatible items -> unload
    Depth Pro 2 images -> pending compatible items -> unload
    Marigold modality  -> aspect-safe groups       -> unload

For Marigold, mixed aspect ratios are grouped by target resolution so the official folder inference path does not stretch unlike images.

Successful tasks are cached. Retry simply restarts the batch and computes stale/missing work.

## Video V1

Video is Appearance-only.

Process:

    source video
      -> deterministic upright PNG frames
      -> Depth Pro 2 infer_video() when enabled
      -> Sapiens provider-major frame analysis
      -> optional ml-sharp frame analysis (experimental temporally)
      -> optional Marigold provider-major frame analysis
      -> per-frame Appearance .sapp
      -> video_appearance_manifest.json

Depth Pro 2 defaults:
- buffered;
- window 16;
- overlap 4;
- one shared focal estimate for the clip.

No application-level crop is performed.

Known-height calibration is intentionally not forwarded to video V1. It would be incorrect to solve `178 cm` independently on every frame. A future clip-level scale solver will handle that once for the sequence.

Physics is always disabled for video V1.

ml-sharp video remains experimental because independent per-frame GS predictions are not a persistent 4D representation.

## Diagnostics

Diagnostics checks:
- provider Python executables;
- repositories/cwd;
- Sapiens configs/checkpoints;
- ml-sharp checkpoint;
- SAM 3D Body checkpoint/MHR model;
- MHR assets.

It deliberately does not:
- import Torch;
- initialize CUDA;
- load a model.

Opening the UI therefore consumes no model VRAM.

## Packaging

The Windows distribution contains two lightweight applications:

    dist/
      HumanAssetBaker/
        HumanAssetBaker.exe
        ...
      HumanAssetBatch/
        HumanAssetBatch.exe
        ...

The GUI is windowed.

The batch engine is a console executable launched by the GUI so stdout progress/log events remain pipeable.

All ML provider environments/checkpoints stay external.
