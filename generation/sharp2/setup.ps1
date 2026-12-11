param([switch]$SkipSemantic, [ValidateSet('legacy','modern','next')][string]$WorkerProfile='legacy',[string]$GsplatSource='')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if ($WorkerProfile -ne 'legacy' -and (Test-Path '.sharp2-raster-profile') -and (Get-Content -Raw '.sharp2-raster-profile').Trim() -eq $WorkerProfile) { throw 'Roll back before modifying the active modern worker.' }
$oldWorkerProfile = $env:SHARP2_WORKER_PROFILE
$env:SHARP2_WORKER_PROFILE = $WorkerProfile
try {
. "$PSScriptRoot/worker-env.ps1"
if (!(Get-Command uv -ErrorAction SilentlyContinue)) { throw 'Install uv first: https://docs.astral.sh/uv/' }
if (!(Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git required' }
function Invoke-Native { param([string]$Exe,[string[]]$Arguments) & $Exe @Arguments; if ($LASTEXITCODE -ne 0) { throw "$Exe failed: $LASTEXITCODE" } }
# Use a dedicated environment; leave LichtFeld's .venv and existing sources untouched.
Invoke-Native uv @('python','install','3.13')
if (!(Test-Path $Sharp2Python)) {
    Invoke-Native uv @('venv','--managed-python','--no-project','--python','3.13',$Sharp2WorkerDir)
}
$managed = & uv python dir
if ($LASTEXITCODE -ne 0) { throw 'Cannot locate uv managed Python directory' }
$expected = $managed | Select-Object -Last 1
# Verify the environment is based on standalone Python, not LichtFeld or Conda.
Invoke-Native $Sharp2Python @('-c',"import sys,os; print(sys.executable, sys.base_prefix); assert sys.version_info[:2]==(3,13); assert os.path.normcase(os.path.commonpath([os.path.realpath(sys.base_prefix),os.path.realpath(sys.argv[1])]))==os.path.normcase(os.path.realpath(sys.argv[1])), 'Unexpected worker base; rename .sharp2-worker and rerun setup'",$expected)
New-Item -ItemType Directory -Force sources | Out-Null
# Single manifest; keep the corrected SHARP checkout separate from legacy.
$pins = Get-Content -Raw -LiteralPath 'sources-lock.json' | ConvertFrom-Json
$sharpName = $Sharp2ProfileSpec.sharp_source
$sourceLocks = @('ml-depth-pro-2','Sharp_Depth_Injection',$sharpName,'splatreg','REFINE') | ForEach-Object {
    @{ Repo=$Sharp2Registry.sources.$_; Name=$_; Rev=$pins.$_ }
}
foreach ($lock in $sourceLocks) {
    if ($lock.Rev -notmatch '^[0-9a-f]{40}$') { throw "Invalid locked revision for $($lock.Name)" }
}
foreach ($lock in $sourceLocks) {
    $repo=$lock.Repo; $name=$lock.Name; $rev=$lock.Rev
    $existingSource = Test-Path "sources/$name"
    if (!$existingSource) { Invoke-Native git @('clone',"https://github.com/$repo.git","sources/$name") }
    if ($existingSource) {
        $origin = (& git -C "sources/$name" remote get-url origin).Trim()
        if ($LASTEXITCODE -ne 0 -or $origin -ne "https://github.com/$repo.git") { throw "Unexpected source origin for $name" }
        $dirty = & git -C "sources/$name" status --porcelain
        if ($LASTEXITCODE -ne 0 -or $dirty) { throw "Shared source $name is not clean. Preserve local changes before migration." }
        $current = (& git -C "sources/$name" rev-parse HEAD).Trim()
        if ($LASTEXITCODE -ne 0) { throw "Cannot read source revision for $name" }
        if ($WorkerProfile -ne 'legacy' -and $current -ne $rev) { throw "Shared source $name is not at the required revision. Migration will not change an existing checkout." }
    }
    if ($WorkerProfile -eq 'legacy' -or !$existingSource) {
    Invoke-Native git @('-C',"sources/$name",'fetch','--all','--tags','--prune')
    Invoke-Native git @('-C',"sources/$name",'checkout','--detach',$rev)
    }
    $actual = (& git -C "sources/$name" rev-parse HEAD).Trim()
    if ($actual -ne $rev) { throw "Source revision mismatch for ${name}: $actual != $rev" }
    Write-Host "Pinned $name @ $actual"
}
if ($WorkerProfile -eq 'next') {
    if (!$GsplatSource -or !(Test-Path -LiteralPath (Join-Path $GsplatSource 'setup.py'))) { throw 'Use migrate-gsplat.ps1 -Next to prepare the pinned source.' }
    $actualGsplat=(& git -C $GsplatSource rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $actualGsplat -ne $pins.'gsplat-modern') { throw 'Unapproved gsplat source for next profile.' }
    $wheelIndex=$Sharp2ProfileSpec.wheel_index; $expectedCuda=$Sharp2ProfileSpec.cuda
    Invoke-Native uv @('pip','install','--python',$Sharp2Python,$Sharp2Torch[0],$Sharp2Vision[0],'--index-url',$wheelIndex)
    Invoke-Native uv @('pip','install','--python',$Sharp2Python,'--constraint',$Sharp2Constraints,'setuptools>=42','wheel','ninja','rich','numpy')
    # Install native 1.6 directly; do not build obsolete gsplat 1.5.3 under torch 2.15.
    Invoke-Native uv @('pip','install','--python',$Sharp2Python,'--constraint',$Sharp2Constraints,'--no-build-isolation',$GsplatSource)
    $gsplatPackage=$Sharp2ProfileSpec.bootstrap_gsplat
} else {
    $wheelIndex=$Sharp2ProfileSpec.wheel_index; $expectedCuda=$Sharp2ProfileSpec.cuda
    Invoke-Native uv @('pip','install','--python',$Sharp2Python,$Sharp2Torch[0],$Sharp2Vision[0],'--index-url',$wheelIndex)
    $gsplatPackage=$Sharp2ProfileSpec.bootstrap_gsplat
}
# SplatReg's pinned build-system omits packaging>=24.2, required by setuptools>=77
# for SPDX license expressions. Bootstrap build tools, then opt out of isolation
# for SplatReg only; do not modify the pinned upstream checkout.
Invoke-Native uv @('pip','install','--python',$Sharp2Python,'--constraint',$Sharp2Constraints,'packaging>=24.2','setuptools>=77','wheel')
Invoke-Native uv @('pip','install','--python',$Sharp2Python,'--constraint',$Sharp2Constraints,'--extra-index-url',$wheelIndex,'--no-build-isolation-package','splatreg','--reinstall-package','sharp',$gsplatPackage,"./sources/$sharpName",'./sources/ml-depth-pro-2','./sources/Sharp_Depth_Injection','./sources/splatreg','OpenEXR','pytest>=8.4,<9','av==16.0.1','opencv-python-headless==4.11.0.86')
Invoke-Native uv @('pip','check','--python',$Sharp2Python)
if (-not $SkipSemantic) {
    & "$PSScriptRoot/semantic-deps.ps1" -Install
    if ($LASTEXITCODE -ne 0) { throw 'Semantic dependencies failed to install' }
}
Invoke-Native $Sharp2Python @('-c',"import torch, torchvision, av, cv2, OpenEXR, sharp, depth_pro_2, sharp_ext, splatreg; assert torch.version.cuda == '$expectedCuda'; assert torch.cuda.is_available(); print(torch.__version__,torch.cuda.get_device_name(),cv2.__version__); print(torch.ones(1,device='cuda').cpu())")
Write-Host 'External Sharp2 worker installed. Run validate.ps1 next.'

} finally {
    if ($null -eq $oldWorkerProfile) { Remove-Item Env:SHARP2_WORKER_PROFILE -ErrorAction SilentlyContinue }
    else { $env:SHARP2_WORKER_PROFILE = $oldWorkerProfile }
}
