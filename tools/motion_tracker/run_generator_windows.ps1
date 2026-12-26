# Prepare an isolated environment and open the generator (Human Asset Baker),
# "Mouvement" tab included. ASCII only: Windows PowerShell 5.1 reads this file.
#   -Check     run the installation self-test, then stop
#   -NoModel   do not download the pose model
param([switch]$Check, [switch]$NoModel)
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Data = Join-Path $env:LOCALAPPDATA "AnatomyProject"
$Venv = Join-Path $Data "motion-venv"
$Python = Join-Path $Venv "Scripts\python.exe"
if (-not (Test-Path $Python)) {
    New-Item -ItemType Directory -Force $Data | Out-Null
    python -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "Python 3.11 or newer (64 bit) is required and must be on PATH" }
}
& $Python -m pip install --disable-pip-version-check -q -r (Join-Path $Here "requirements-pose.txt")
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }

if ($Check) {
    Set-Location $Here
    & $Python -m motion_tracker.selftest --out (Join-Path $Data "motion-selftest")
    if ($LASTEXITCODE -ne 0) { throw "Self-test failed, see the report above" }
    Write-Host "Report: $Data\motion-selftest\selftest_report.json"
    return
}

if (-not $NoModel) {
    $Model = Join-Path $Data "models\pose_landmarker_heavy.task"
    if (-not (Test-Path $Model)) {
        New-Item -ItemType Directory -Force (Split-Path $Model) | Out-Null
        $Url = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/1/pose_landmarker_heavy.task"
        $ProgressPreference = "SilentlyContinue"
        Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile "$Model.part"
        Move-Item -Force "$Model.part" $Model
    }
    $env:MOTION_POSE_MODEL = $Model
}
Set-Location (Join-Path $Here "..\sapiens_physics_baker")
& $Python humanasset_app.py
