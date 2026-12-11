# Sapiens Physics Baker bridge

UE does not import Sapiens, SAM 3D Body, MHR or Marigold Python packages.

USapiensPhysicsBakerSubsystem launches the standalone baker and captures its stdout pipe. Lines prefixed with SPHYSICS_EVENT= are parsed into task/progress/VRAM state; all lines remain available through GetFullLog and CopyFullLogToClipboard.

## GPU handshake

The default launch config requires an explicit GPU-release handshake.

1. StartBake stores the job and enters PreparingGpu.
2. OnGpuReleaseRequested fires.
3. Renderer/UI code releases optional GPU-heavy resources and waits for them to be actually released.
4. Call ConfirmGpuReadyAndLaunch.
5. The baker runs one disposable ML worker at a time.
6. On terminal success/failure/cancellation, OnGpuRestoreRequested fires once.

This avoids launching a 5B Sapiens or Marigold worker while the current GS/OpenXR resources still occupy VRAM.

## Cancellation

CancelBake terminates the baker process with KillTree enabled. This matters because the official Marigold V2 scripts/infer.py launches an evaluator child process.

## Launch examples

Installed console launcher:

    Executable = Q:/AI/envs/baker/Scripts/sphysics-bake.exe
    ArgumentsBeforeJob = ""

Python module form:

    Executable = Q:/AI/envs/baker/python.exe
    ArgumentsBeforeJob = "-m sphysics.cli"

JobJsonPath is always appended as one quoted argument.

The subsystem intentionally does not auto-unload the active splat renderer yet. The renderer owns its GPU lifetime, so the release/restore delegates are the safe integration point.
