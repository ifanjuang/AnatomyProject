[CmdletBinding()]
param(
 [Parameter(Mandatory)][string]$EngineRoot,
 [string]$ProjectPath = "$PSScriptRoot/../../projects/Splatviewer_UE/Splatviewer.uproject",
 [Parameter(Mandatory)][string]$ArchiveDirectory,
 [ValidateSet('Development','Shipping')][string]$Configuration='Development'
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $EngineRoot).Path
& "$PSScriptRoot/Audit.ps1" -EngineRoot $root | Out-Host
$project=(Resolve-Path -LiteralPath $ProjectPath).Path
$archive=[IO.Path]::GetFullPath($ArchiveDirectory)
$uat=Join-Path $root 'Engine/Build/BatchFiles/RunUAT.bat'
& $uat BuildCookRun "-project=$project" -noP4 -platform=Win64 "-clientconfig=$Configuration" -build -cook -stage -pak -archive "-archivedirectory=$archive" -unattended -utf8output
if ($LASTEXITCODE -ne 0) { throw "UAT failed: $LASTEXITCODE" }
