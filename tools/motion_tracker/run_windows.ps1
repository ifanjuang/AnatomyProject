# Isolated environment (.venv, ignored by git), then the interface alone.
# -Pose adds MediaPipe; the .task model is downloaded separately (README.md).
param([switch]$Pose)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $MyInvocation.MyCommand.Path)
if (-not (Test-Path ".venv")) { python -m venv .venv }
$Python = ".venv\Scripts\python.exe"
$Requirements = if ($Pose) { "requirements-pose.txt" } else { "requirements.txt" }
& $Python -m pip install --disable-pip-version-check -r $Requirements
if ($LASTEXITCODE -ne 0) { throw "Installation impossible" }
& $Python -m motion_tracker
