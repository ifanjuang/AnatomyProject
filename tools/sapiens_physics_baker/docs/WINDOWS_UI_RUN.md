# Human Asset Baker Windows UI

The Windows frontend is intentionally ML-free.

## Development launch

From the lightweight baker environment:

    python -m pip install -e ".[ui]"
    humanasset-ui

or:

    python -m sphysics.windows_app

## Build the Windows application

Run:

    powershell -ExecutionPolicy Bypass -File .\build_windows_ui.ps1

The build uses two PyInstaller `onedir` applications:

    dist\HumanAssetBaker\HumanAssetBaker.exe
    dist\HumanAssetBatch\HumanAssetBatch.exe

`HumanAssetBaker.exe` is the windowed UI.

`HumanAssetBatch.exe` is the console batch engine launched by the UI through a pipe. Keeping it separate preserves stdout/stderr progress events while the UI itself remains console-free.

Reason:
- provider Python environments remain external;
- provider workers are included as raw Python files in the batch package;
- Sapiens2 / Depth Pro 2 / ml-sharp / Marigold / SAM 3D Body / MHR are not bundled;
- the batch process remains cancellable as a process tree.

Distribute both folders together under the same `dist` directory.

## Base configuration

The UI edits a copy of the selected `sphysics.job.v1` base configuration.

The base configuration retains:
- provider Python executable paths;
- repository paths;
- checkpoints;
- Sapiens configs;
- MHR assets;
- advanced fusion settings.

The UI overrides the normal user-facing choices:
- Sapiens vs ml-sharp geometry;
- Depth Pro 2 on/off and model;
- Sapiens Matting / Normal;
- optional Sapiens Pointmap auxiliary for ml-sharp;
- known height for still images;
- structural body;
- Physics;
- Marigold Depth / Normal / Albedo;
- DP2 video window/overlap.

## Video V1

Video:
- never enables Physics;
- uses the same decoded upright PNG frames for all providers;
- uses native Depth Pro 2 `infer_video` when DP2 is enabled;
- defaults to buffered 16-frame windows / 4-frame overlap;
- does not accept known-height calibration yet because scale must be solved once per clip rather than independently per frame.

The UI therefore removes the known-height override from video sources while retaining it for still images.

## Cancellation

On Windows the UI uses `taskkill /T /F` for cancellation so provider child processes are terminated with the batch process.

## Diagnostics

The Diagnostics button verifies configured paths without:
- importing Torch;
- initializing CUDA;
- loading models.

This is deliberate: opening the UI must not consume GPU memory.
