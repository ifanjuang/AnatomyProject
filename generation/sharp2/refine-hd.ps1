param([Parameter(Mandatory=$true)][string]$Job,[ValidateSet('color','coverage')][string]$Mode='color',[ValidateRange(1,100)][int]$Steps=12,[double]$MaxMP=1,[switch]$Antialias,[switch]$Visibility,[string]$NormalMap)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path $Sharp2Python)) { throw 'Validated .sharp2-worker not found. Do not use LichtFeld .venv.' }
$Job=(Resolve-Path -LiteralPath $Job).Path
# Independent forward/backward probe, may compile gsplat once. No installation.
& $Sharp2Python -u "$PSScriptRoot/gsplat_probe.py"
if ($LASTEXITCODE -ne 0) { throw 'gsplat GPU probe failed; base PLY untouched.' }
$mp=$MaxMP.ToString([Globalization.CultureInfo]::InvariantCulture)
$refArgs=@('-u',"$PSScriptRoot/refine_surface.py",$Job,'--mode',$Mode,'--steps',"$Steps",'--max-mp',$mp)
if ($Antialias) { $refArgs+='--antialias' }
if ($Visibility -or $NormalMap) { $refArgs+='--visibility' }
if ($NormalMap) { $refArgs+=@('--normal-map',(Resolve-Path -LiteralPath $NormalMap).Path) }
& $Sharp2Python @refArgs
if ($LASTEXITCODE -ne 0) { throw 'HD refinement failed; base PLY untouched.' }
