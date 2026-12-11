param(
    [string]$Revision = '', # empty uses the reviewed revision or an existing lock
    [string]$CudaToolkit = '',
    [switch]$SkipSemantic,
    [switch]$PrepareOnly,
    [switch]$Rollback,
    [switch]$Next,
    [ValidateSet('legacy','modern')][string]$RollbackTo='legacy',
    [string]$SmokeImage = ''
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$profileFile = Join-Path $PSScriptRoot '.sharp2-raster-profile'
$candidateProfile = if ($Next) { 'next' } else { 'modern' }
$registry = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'engine-registry.json') | ConvertFrom-Json
$expectedCuda = $registry.profiles.$candidateProfile.cuda
$lockFile = Join-Path $PSScriptRoot ".gsplat-$candidateProfile.lock"
$validationFile = Join-Path $PSScriptRoot ".gsplat-$candidateProfile-validation.json"
$active = if (Test-Path -LiteralPath $profileFile) { (Get-Content -Raw -LiteralPath $profileFile).Trim() } else { 'legacy' }

function Set-Profile([string]$Profile) {
    $tmp = "$profileFile.$([Guid]::NewGuid().ToString('N')).tmp"
    $backup = "$tmp.bak"
    try {
        [IO.File]::WriteAllText($tmp,$Profile,[Text.UTF8Encoding]::new($false))
        if (Test-Path -LiteralPath $profileFile) { [IO.File]::Replace($tmp,$profileFile,$backup) }
        else { [IO.File]::Move($tmp,$profileFile) }
    } finally {
        foreach ($path in @($tmp,$backup)) { if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue } }
    }
}
function Invoke-Checked([string]$Exe,[string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe failed ($LASTEXITCODE). Active profile unchanged." }
}
if ($Rollback) {
    $rollbackDir=$registry.profiles.$RollbackTo.directory
    if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot "$rollbackDir/Scripts/python.exe"))) { throw 'Rollback worker missing.' }
    if ($RollbackTo -eq 'modern') {
        $cert=Join-Path $PSScriptRoot '.gsplat-modern-validation.json'
        if (!(Test-Path -LiteralPath $cert) -or (Get-Content -Raw -LiteralPath $cert | ConvertFrom-Json).status -ne 'passed') { throw 'Modern worker has no passed validation record.' }
    }
    Set-Profile $RollbackTo
    Write-Host "$RollbackTo worker selected. No packages removed."
    return
}
if ($Next -and !$PrepareOnly -and !$SmokeImage) { throw 'Next activation requires -SmokeImage (real model validation). Use -PrepareOnly for preflight only.' }
if ($active -notin @('legacy','modern') -or $active -eq $candidateProfile) { throw 'Candidate already active or profile invalid. Roll back before rebuilding.' }
if (!(Get-Command git -ErrorAction SilentlyContinue) -or !(Get-Command uv -ErrorAction SilentlyContinue)) { throw 'Git and uv are required.' }
$oldEnv = @{}
foreach ($name in @('SHARP2_WORKER_PROFILE','CUDA_HOME','CUDA_PATH','PATH','MAX_JOBS','TORCH_CUDA_ARCH_LIST','TORCH_EXTENSIONS_DIR','PYTHONHOME','PYTHONPATH','VIRTUAL_ENV','PYTHONEXECUTABLE','__PYVENV_LAUNCHER__','PYTHONUSERBASE','PYTHONNOUSERSITE','PYTHONIOENCODING')) { $oldEnv[$name]=[Environment]::GetEnvironmentVariable($name,'Process') }
try {
    if ($CudaToolkit) {
        $toolkit=(Resolve-Path -LiteralPath $CudaToolkit).Path
        $env:CUDA_HOME=$toolkit; $env:CUDA_PATH=$toolkit; $env:PATH="$toolkit\bin;$env:PATH"
    } elseif ($env:CUDA_HOME) {
        $env:CUDA_PATH=$env:CUDA_HOME; $env:PATH="$env:CUDA_HOME\bin;$env:PATH"
    } elseif ($env:CUDA_PATH) {
        $env:CUDA_HOME=$env:CUDA_PATH; $env:PATH="$env:CUDA_PATH\bin;$env:PATH"
    }
    if (!(Get-Command cl.exe -ErrorAction SilentlyContinue)) { throw 'Open an x64 Visual Studio Developer PowerShell (MSVC C++ build tools required).' }
    if (!(Get-Command nvcc.exe -ErrorAction SilentlyContinue)) { throw "CUDA Toolkit $expectedCuda required. Use -CudaToolkit with its installed path." }
    $nvcc = & nvcc.exe --version | Out-String
    if ($LASTEXITCODE -ne 0 -or $nvcc -notmatch ('release '+[regex]::Escape($expectedCuda)+'\b')) { throw "CUDA Toolkit $expectedCuda required for this worker." }
    if (!$env:MAX_JOBS) { $env:MAX_JOBS='4' }
    if (!$env:TORCH_CUDA_ARCH_LIST) { $env:TORCH_CUDA_ARCH_LIST='8.9' } # RTX 4090, overridable for another GPU
    $env:SHARP2_WORKER_PROFILE=$candidateProfile
    . "$PSScriptRoot/worker-env.ps1"
    $repo='https://github.com/'+$registry.sources.'gsplat-modern'+'.git'
    if (Test-Path -LiteralPath $lockFile) {
        $pinned=(Get-Content -Raw -LiteralPath $lockFile).Trim()
        if ($Revision -and $Revision -ne $pinned) { throw 'Existing gsplat revision lock differs. Preserve the existing candidate before changing revisions.' }
        $Revision=$pinned
    } elseif (!$Revision) {
        $Revision=(Get-Content -Raw -LiteralPath 'sources-lock.json' | ConvertFrom-Json).'gsplat-modern' # reviewed upstream main
    }
    if ($Revision -notmatch '^[0-9a-f]{40}$') { throw 'gsplat revision must be a full 40-character commit SHA.' }
    Write-Host "gsplat candidate revision: $Revision"
    # Do not reuse stale success records after an attempted rebuild.
    if (Test-Path -LiteralPath $validationFile) { Remove-Item -LiteralPath $validationFile -Force }
    New-Item -ItemType Directory -Force sources | Out-Null
    $source=Join-Path $PSScriptRoot "sources/gsplat-$candidateProfile"
    if (!(Test-Path -LiteralPath $source)) { Invoke-Checked git @('clone','--no-checkout',$repo,$source) }
    $origin=(& git -C $source remote get-url origin).Trim()
    if ($LASTEXITCODE -ne 0 -or $origin -ne $repo) { throw 'Unexpected gsplat source origin.' }
    # A --no-checkout clone has a populated HEAD but an empty worktree; check
    # tracked edits on existing checked-out candidates only.
    if (Test-Path -LiteralPath (Join-Path $source 'setup.py')) {
        $dirty=& git -C $source status --porcelain
        if ($LASTEXITCODE -ne 0 -or $dirty) { throw 'gsplat candidate checkout has local modifications.' }
    }
    Invoke-Checked git @('-C',$source,'fetch','origin',$Revision)
    Invoke-Checked git @('-C',$source,'checkout','--detach',$Revision)
    Invoke-Checked git @('-C',$source,'submodule','update','--init','--recursive')
    $actual=(& git -C $source rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $actual -ne $Revision) { throw 'gsplat commit mismatch.' }
    [IO.File]::WriteAllText($lockFile,$Revision,[Text.UTF8Encoding]::new($false))
    if ($Next) {
        & "$PSScriptRoot/setup.ps1" -WorkerProfile next -GsplatSource $source -SkipSemantic:$SkipSemantic
    } else {
        & "$PSScriptRoot/setup.ps1" -WorkerProfile modern -SkipSemantic:$SkipSemantic
        Invoke-Checked uv @('pip','install','--python',$Sharp2Python,'--constraint',$Sharp2Constraints,'setuptools>=42','wheel','ninja','rich','numpy')
        Invoke-Checked uv @('pip','install','--python',$Sharp2Python,'--constraint',$Sharp2Constraints,'--no-build-isolation',$source)
    }
    Invoke-Checked uv @('pip','check','--python',$Sharp2Python)
    # Detect a resolver silently replacing the local compiled build with a
    # same-version index wheel. PEP 610 records its source directory.
    Invoke-Checked $Sharp2Python @('-c',"import importlib.metadata as m,json,sys; from pathlib import Path; from urllib.parse import urlparse; from urllib.request import url2pathname; d=json.loads(m.distribution('gsplat').read_text('direct_url.json')); u=urlparse(d['url']); assert u.scheme=='file' and Path(url2pathname(u.path)).resolve()==Path(sys.argv[1]).resolve(), d",$source)
    $reportDir=Join-Path $PSScriptRoot ("validation_reports/$candidateProfile-"+[Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force $reportDir | Out-Null
    $probeLog=Join-Path $reportDir 'gsplat-probe.log'
    $probeArgs=@('-u',"$PSScriptRoot/gsplat_probe.py",'--require-sparse')
    $baselineDir=$registry.profiles.$active.directory
    $legacyPython=Join-Path $PSScriptRoot "$baselineDir/Scripts/python.exe"
    if (Test-Path -LiteralPath $legacyPython) {
        $reference=Join-Path $reportDir 'legacy-raster.npz'
        $candidateEnv=@{}
        foreach ($name in @('CUDA_HOME','CUDA_PATH','PATH','TORCH_EXTENSIONS_DIR','SHARP2_WORKER_PROFILE')) { $candidateEnv[$name]=[Environment]::GetEnvironmentVariable($name,'Process');[Environment]::SetEnvironmentVariable($name,$oldEnv[$name],'Process') }
        if ($active -eq 'modern') { $env:TORCH_EXTENSIONS_DIR=Join-Path $PSScriptRoot "$baselineDir/torch_extensions" }
        $env:SHARP2_WORKER_PROFILE=$active
        try {
            & $legacyPython -u "$PSScriptRoot/gsplat_probe.py" --reference-output $reference 2>&1 | Tee-Object -FilePath (Join-Path $reportDir 'legacy-probe.log')
            if ($LASTEXITCODE -ne 0) { throw 'Legacy dense GPU probe failed; active worker unchanged.' }
        } finally { foreach ($name in $candidateEnv.Keys) { [Environment]::SetEnvironmentVariable($name,$candidateEnv[$name],'Process') } }
        $probeArgs+=@('--compare-reference',$reference)
    } else {
        if ($Next -and !$PrepareOnly) { throw 'Next activation requires an installed baseline worker for dense parity and rollback.' }
        Write-Warning 'No baseline worker available; cross-version parity and rollback unavailable.'
    }
    & $Sharp2Python @probeArgs 2>&1 | Tee-Object -FilePath $probeLog
    if ($LASTEXITCODE -ne 0) { throw 'Dense/sparse GPU probe failed; active worker unchanged.' }
    $probe = Get-Content -LiteralPath $probeLog | Select-Object -Last 1 | ConvertFrom-Json
    if ($probe.status -ne 'passed' -or $probe.sparse_probe.status -ne 'passed' -or $probe.cuda -ne $expectedCuda -or $probe.gsplat -ne $Sharp2ProfileSpec.target_gsplat) { throw 'GPU parity probe did not certify the candidate.' }
    if ($probe.torch -ne ($Sharp2Torch[0] -replace '^torch==','')) { throw 'Unexpected PyTorch build in next worker.' }
    if ((Test-Path -LiteralPath $legacyPython) -and $probe.dense_cross_version.status -ne 'passed') { throw 'Cross-version GPU parity not verified.' }
    $validateArgs=@("$PSScriptRoot/validate.py",'--report-dir',(Join-Path $reportDir 'validation'),'--require-updated-sharp','--expected-cuda',$expectedCuda)
    if ($Next) { $validateArgs+='--require-enhanced-topology' }
    if ($SkipSemantic) { $validateArgs+='--skip-semantic' }
    if ($SmokeImage) { $validateArgs+=@('--smoke-image',(Resolve-Path -LiteralPath $SmokeImage).Path) }
    Invoke-Checked $Sharp2Python $validateArgs
    $freeze=& uv pip freeze --python $Sharp2Python
    if ($LASTEXITCODE -ne 0) { throw 'Cannot record installed dependency versions.' }
    $freeze | Set-Content -LiteralPath (Join-Path $reportDir 'requirements.freeze.txt') -Encoding UTF8
    @{profile=$candidateProfile; previous_profile=$active; revision=$Revision; source_manifest_sha256=(Get-FileHash -LiteralPath 'sources-lock.json' -Algorithm SHA256).Hash.ToLowerInvariant(); status='passed'; executable=$Sharp2Python; report=$reportDir; probe=$probe; smoke_image=[bool]$SmokeImage} | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $validationFile -Encoding UTF8
    if (!$PrepareOnly) { Set-Profile $candidateProfile; Write-Host "$candidateProfile candidate activated." }
    else { Write-Host 'Candidate validated; active profile unchanged (-PrepareOnly).' }
    Write-Host "Validation report: $reportDir"
} finally {
    foreach ($name in $oldEnv.Keys) { [Environment]::SetEnvironmentVariable($name,$oldEnv[$name],'Process') }
}
