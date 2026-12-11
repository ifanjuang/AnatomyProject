[CmdletBinding()]
param([Parameter(Mandatory)][string]$EngineRoot, [string]$OutputPath)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $EngineRoot).Path
$versionPath = Join-Path $root 'Engine/Build/Build.version'
if (!(Test-Path -LiteralPath $versionPath)) { throw "Invalid engine root: $root" }
$v = Get-Content -LiteralPath $versionPath -Raw | ConvertFrom-Json
if ($v.MajorVersion -ne 5 -or $v.MinorVersion -ne 9) { throw 'Expected UE 5.9' }
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$vs = @()
if (Test-Path -LiteralPath $vswhere) {
    $vs = @(& $vswhere -all -prerelease -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -format json | ConvertFrom-Json)
}
$gpu = @(Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion)
$report = [ordered]@{
    timestampUtc = [DateTime]::UtcNow.ToString('o')
    engineRoot = $root
    engineVersion = $v
    editorPresent = Test-Path -LiteralPath (Join-Path $root 'Engine/Binaries/Win64/UnrealEditor.exe')
    buildScriptPresent = Test-Path -LiteralPath (Join-Path $root 'Engine/Build/BatchFiles/Build.bat')
    visualStudio = @($vs | Select-Object installationVersion, installationPath, displayName)
    gpu = $gpu
}
$json = $report | ConvertTo-Json -Depth 10
if ($OutputPath) { Set-Content -LiteralPath $OutputPath -Value $json -Encoding UTF8 }
$json
