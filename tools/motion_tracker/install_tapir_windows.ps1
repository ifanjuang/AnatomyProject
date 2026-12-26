# Optional BootsTAPIR backend for the Windows motion generator.
$ErrorActionPreference = 'Stop'
$Data = Join-Path $env:LOCALAPPDATA 'AnatomyProject'
$Python = Join-Path $Data 'motion-venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) {
    throw 'Launch run_generator_windows.ps1 first, then close the generator.'
}
function Invoke-MotionPython {
    & $Python @args
    if ($LASTEXITCODE -ne 0) { throw 'Motion Python command failed. See the error above.' }
}
$Model = Join-Path $Data 'models\bootstapir_checkpoint_v2.pt'
New-Item -ItemType Directory -Force (Split-Path $Model) | Out-Null
# Keep existing PyTorch builds (including CUDA). Install only the PyTorch inference dependencies.
& $Python -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('torch') else 1)"
if ($LASTEXITCODE -ne 0) { Invoke-MotionPython -m pip install 'torch==2.8.0' }
Invoke-MotionPython -m pip install 'einshape==1.0' 'dm-tree==0.1.9'
Invoke-MotionPython -m pip install --no-deps 'https://github.com/google-deepmind/tapnet/archive/ceedd60bb9f6c9f7c74796e4445aff6c6ddf7c9b.zip'
Invoke-MotionPython -c "import cv2, torch, tree; from tapnet.torch import tapir_model"
$TestModel = "import sys; from motion_tracker.tapir import load; print('BootsTAPIR OK', load(sys.argv[1])[1])"
Push-Location $PSScriptRoot
try {
    if (Test-Path -LiteralPath $Model) {
        Invoke-MotionPython -c $TestModel $Model
    } else {
        $ProgressPreference = 'SilentlyContinue'
        Invoke-WebRequest -UseBasicParsing -Uri 'https://storage.googleapis.com/dm-tapnet/bootstap/bootstapir_checkpoint_v2.pt' -OutFile "$Model.part"
        Invoke-MotionPython -c $TestModel "$Model.part"
        Move-Item -LiteralPath "$Model.part" -Destination $Model
    }
} finally {
    Pop-Location
}
Write-Host "Restart the generator and enable TAPIR in Analyse."
