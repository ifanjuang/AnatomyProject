[CmdletBinding()]
param(
 [Parameter(Mandatory)][string]$EngineRoot,
 [string]$ProjectPath = "$PSScriptRoot/../../projects/Splatviewer_UE/Splatviewer.uproject",
 [ValidateSet('Development','Shipping')][string]$Configuration='Development',
 [switch]$Editor
)
$ErrorActionPreference='Stop'
if ($Editor -and $Configuration -eq 'Shipping') { throw 'Shipping Editor is not supported' }
$root=(Resolve-Path -LiteralPath $EngineRoot).Path
& "$PSScriptRoot/Audit.ps1" -EngineRoot $root | Out-Host
$project=(Resolve-Path -LiteralPath $ProjectPath).Path
$target=if ($Editor) {'SplatviewerEditor'} else {'Splatviewer'}
$build=Join-Path $root 'Engine/Build/BatchFiles/Build.bat'
& $build $target Win64 $Configuration "-Project=$project" -WaitMutex
if ($LASTEXITCODE -ne 0) { throw "UBT failed: $LASTEXITCODE" }
