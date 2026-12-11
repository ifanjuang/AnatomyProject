# Dot-source from a child PowerShell process. No permanent environment changes.
foreach ($key in @('PYTHONHOME','PYTHONPATH','VIRTUAL_ENV','PYTHONEXECUTABLE','__PYVENV_LAUNCHER__','PYTHONUSERBASE')) {
    Remove-Item "Env:$key" -ErrorAction SilentlyContinue
}
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONIOENCODING = 'utf-8'
$profileFile = Join-Path $PSScriptRoot '.sharp2-raster-profile'
if (Test-Path Env:SHARP2_WORKER_PROFILE) { $Sharp2WorkerProfile = $env:SHARP2_WORKER_PROFILE }
elseif (Test-Path -LiteralPath $profileFile) { $Sharp2WorkerProfile = (Get-Content -Raw -LiteralPath $profileFile).Trim() }
else { $Sharp2WorkerProfile = 'legacy' }
# Shared, versioned catalogue. Never execute commands stored in the catalogue.
$Sharp2Registry = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'engine-registry.json') | ConvertFrom-Json
if ($Sharp2Registry.schema_version -ne 1 -or $Sharp2WorkerProfile -cnotin @('legacy','modern','next')) { throw "Invalid Sharp2 worker profile: $Sharp2WorkerProfile" }
$Sharp2ProfileSpec = $Sharp2Registry.profiles.$Sharp2WorkerProfile
$Sharp2WorkerDir = $Sharp2ProfileSpec.directory
# Local, non-versioned directory overrides; never override software constraints.
$localFile = Join-Path $PSScriptRoot '.sharp2-worker-local.json'
if (Test-Path -LiteralPath $localFile) {
    $local = Get-Content -Raw -LiteralPath $localFile | ConvertFrom-Json -ErrorAction Stop
    if ($local -isnot [pscustomobject] -or $local.schema_version -ne 1 -or $local.directories -isnot [pscustomobject]) { throw 'Invalid local worker configuration' }
    foreach ($entry in $local.directories.PSObject.Properties) {
        if ($entry.Name -cnotin @('legacy','modern','next') -or $entry.Value -isnot [string] -or $entry.Value -cnotmatch '^\.sharp2-worker(?:-[a-z0-9]+)?\z') { throw 'Invalid local worker directory' }
    }
    $entry = $local.directories.PSObject.Properties[$Sharp2WorkerProfile]
    if ($null -ne $entry) { $Sharp2WorkerDir = $entry.Value }
}
if ($Sharp2WorkerDir -cnotmatch '^\.sharp2-worker(?:-[a-z0-9]+)?$' -or $Sharp2ProfileSpec.constraints -cnotmatch '^worker-constraints(?:-[a-z0-9]+)?\.txt$') { throw 'Unsafe profile paths' }
$Sharp2Python = Join-Path $PSScriptRoot "$Sharp2WorkerDir/Scripts/python.exe"
if ($Sharp2ProfileSpec.isolated_extensions -or $Sharp2WorkerDir -cne $Sharp2ProfileSpec.directory) { $env:TORCH_EXTENSIONS_DIR = Join-Path $PSScriptRoot "$Sharp2WorkerDir/torch_extensions" }
$Sharp2Constraints = Join-Path $PSScriptRoot $Sharp2ProfileSpec.constraints
$Sharp2Torch = @(Get-Content -LiteralPath $Sharp2Constraints | Where-Object { $_ -cmatch '^torch==' })
$Sharp2Vision = @(Get-Content -LiteralPath $Sharp2Constraints | Where-Object { $_ -cmatch '^torchvision==' })
$cudaTag = 'cu' + $Sharp2ProfileSpec.cuda.Replace('.','')
if ($Sharp2Torch.Count -ne 1 -or $Sharp2Vision.Count -ne 1 -or $Sharp2Torch[0] -cnotmatch ('^torch==[0-9.]+\+'+$cudaTag+'$') -or $Sharp2Vision[0] -cnotmatch ('^torchvision==[0-9.]+\+'+$cudaTag+'$') -or $Sharp2ProfileSpec.wheel_index -cne ('https://download.pytorch.org/whl/'+$cudaTag)) { throw 'Invalid torch/CUDA constraints' }
