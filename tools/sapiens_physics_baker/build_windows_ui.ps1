$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

python -m pip install -e ".[ui,build]"

python -m PyInstaller --noconfirm --clean --onedir --console --name HumanAssetBatch --add-data "sphysics/workers;sphysics/workers" humanasset_batch_app.py
python -m PyInstaller --noconfirm --clean --onedir --windowed --name HumanAssetBaker --add-data "config.example.json;." humanasset_app.py

Write-Host ""
Write-Host "Built GUI:   $Root\dist\HumanAssetBaker\HumanAssetBaker.exe"
Write-Host "Built batch: $Root\dist\HumanAssetBatch\HumanAssetBatch.exe"
Write-Host "Distribute both folders together under the same dist directory."
Write-Host "Provider Python environments/checkpoints remain external and are configured in the base JSON."
