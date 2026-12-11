[CmdletBinding()]
param(
 [Parameter(Mandatory)][string]$EngineRoot,
 [string]$ProjectPath="$PSScriptRoot/../../projects/Splatviewer_UE/Splatviewer.uproject"
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $EngineRoot).Path
$project=(Resolve-Path -LiteralPath $ProjectPath).Path
$script=(Resolve-Path -LiteralPath "$PSScriptRoot/GenerateLabMap.py").Path
$editor=Join-Path $root 'Engine/Binaries/Win64/UnrealEditor-Cmd.exe'
& $editor $project -run=pythonscript "-script=$script" -unattended -nop4 -nosplash
if ($LASTEXITCODE -ne 0) { throw "Map generation failed: $LASTEXITCODE" }
$map=Join-Path (Split-Path $project) 'Content/Maps/RendererLab.umap'
if (!(Test-Path -LiteralPath $map)) { throw 'RendererLab map was not generated' }
Write-Output $map
