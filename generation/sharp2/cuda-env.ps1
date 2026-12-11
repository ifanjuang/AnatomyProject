# Dot-source AFTER worker-env.ps1. Process-only Windows compiler environment.
# Never install/upgrade anything or remove compiled caches.
# Known-qualified Legacy/Modern toolkit: CUDA 12.8 with MSVC 14.44.
if (!$Sharp2ProfileSpec -or !(Test-Path -LiteralPath $Sharp2Python)) { throw 'Load worker-env.ps1 before cuda-env.ps1' }
$toolkitVersion = [string]$Sharp2ProfileSpec.cuda
$toolkitVar = 'CUDA_PATH_V' + $toolkitVersion.Replace('.','_')
$toolkitCandidates = @($env:CUDA_HOME, [Environment]::GetEnvironmentVariable($toolkitVar), $env:CUDA_PATH, (Join-Path $env:ProgramFiles "NVIDIA GPU Computing Toolkit\CUDA\v$toolkitVersion"))
$cuda = $null
foreach ($candidate in $toolkitCandidates) {
    if (!$candidate) { continue }
    $nvcc = Join-Path $candidate 'bin/nvcc.exe'
    if (!(Test-Path -LiteralPath $nvcc -PathType Leaf)) { continue }
    $nvccOutput = & $nvcc --version
    if ($LASTEXITCODE -eq 0 -and ($nvccOutput -join ' ') -match ('release\s+' + [regex]::Escape($toolkitVersion) + '(?:,|\s|$)')) { $cuda = (Resolve-Path -LiteralPath $candidate).Path; break }
}
if (!$cuda) { throw "CUDA environment: toolkit $toolkitVersion not found; no packages were changed." }
$toolset = $env:SHARP2_MSVC_TOOLSET
if (!$toolset -and $toolkitVersion -eq '12.8') { $toolset = '14.44' }
if ($toolset -and $toolset -notmatch '^14\.\d{2}(?:\.\d{4,5})?$') { throw 'Invalid SHARP2_MSVC_TOOLSET' }
$cl = Get-Command cl.exe -ErrorAction SilentlyContinue
$needsCompiler = (!$cl -or $env:VSCMD_ARG_TGT_ARCH -ne 'x64' -or ($toolset -and $env:VCToolsVersion -notlike "$toolset*"))
if ($needsCompiler) {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
    $vsRoots = @($env:SHARP2_VS_PATH, $env:VSINSTALLDIR, 'D:\Programmes\Microsoft Visual Studio\18\Community')
    if (Test-Path -LiteralPath $vswhere) {
        $vsRoots += @(& $vswhere -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath)
    }
    $configured = $false
    foreach ($vs in ($vsRoots | Where-Object { $_ } | Select-Object -Unique)) {
        $vcvars = Join-Path $vs 'VC/Auxiliary/Build/vcvars64.bat'
        if (!(Test-Path -LiteralPath $vcvars -PathType Leaf)) { continue }
        if ($toolset) {
            $toolsetDir = Join-Path $vs 'VC/Tools/MSVC'
            if (!(Get-ChildItem -LiteralPath $toolsetDir -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -like "$toolset*" })) { continue }
        }
        # cmd.exe's CALL preserves environment changes for the subsequent SET.
        $opts = if ($toolset) { "-vcvars_ver=$toolset" } else { '' }
        $lines = & cmd.exe /d /c "call `"$vcvars`" $opts >nul && set"
        if ($LASTEXITCODE -ne 0) { continue }
        foreach ($line in $lines) {
            if ($line -match '^([^=]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1],$matches[2],'Process') }
        }
        $configured = $true; break
    }
    if (!$configured) { throw "CUDA environment: Visual Studio x64 toolset '$toolset' unavailable. Set SHARP2_VS_PATH or install the compatible MSVC toolset." }
}
if (!(Get-Command cl.exe -ErrorAction SilentlyContinue) -or $env:VSCMD_ARG_TGT_ARCH -ne 'x64' -or ($toolset -and $env:VCToolsVersion -notlike "$toolset*")) { throw 'CUDA environment: compiler initialization failed' }
$env:CUDA_HOME = $cuda
$env:CUDA_PATH = $cuda
$env:CUDA_INC_PATH = Join-Path $cuda 'include'
# Avoid selecting another toolkit's DLLs/compiler while retaining unrelated PATH entries.
$env:PATH = (Join-Path $cuda 'bin') + ';' + (($env:PATH -split ';' | Where-Object { $_ -and $_ -notmatch '(?i)NVIDIA GPU Computing Toolkit[\\/]CUDA[\\/]' }) -join ';')
Remove-Item Env:CUDNN_HOME,Env:CUDNN_PATH -ErrorAction SilentlyContinue
$env:DISTUTILS_USE_SDK = '1'
if (!$env:MAX_JOBS) { $env:MAX_JOBS = '4' }
# Use the actual worker and enumerate all visible architectures, not a hardcoded 4090.
$arch = & $Sharp2Python -c "import torch; assert torch.version.cuda == '$toolkitVersion', (torch.version.cuda, '$toolkitVersion'); assert torch.cuda.is_available(), 'CUDA unavailable'; print(';'.join(sorted({'.'.join(map(str,torch.cuda.get_device_capability(i))) for i in range(torch.cuda.device_count())})))"
if ($LASTEXITCODE -ne 0 -or !($arch -join '') -or ($arch -join '') -notmatch '^\d+\.\d+(;\d+\.\d+)*$') { throw 'CUDA environment: worker architecture/toolkit mismatch' }
$env:TORCH_CUDA_ARCH_LIST = $arch -join ''
if (!(Get-Command ninja.exe -ErrorAction SilentlyContinue)) { throw 'CUDA environment: ninja.exe missing from PATH' }
Write-Host "Sharp2 CUDA preflight: toolkit=$cuda MSVC=$env:VCToolsVersion arch=$env:TORCH_CUDA_ARCH_LIST cache=$env:TORCH_EXTENSIONS_DIR"
