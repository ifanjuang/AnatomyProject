param([string]$Manifest='', [string]$ReportDir='', [ValidateRange(1,8000000)][int]$PerspectiveMaxPixels=1000000, [ValidateRange(0,8000000)][int]$PerspectiveDetailPixels=3000000, [switch]$CompareLegacy, [switch]$FullSuite)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/worker-env.ps1"
. "$PSScriptRoot/cuda-env.ps1"
$args2=@('-X','faulthandler','-u',(Join-Path $PSScriptRoot 'qualify_7g.py'),'--perspective-max-pixels',[string]$PerspectiveMaxPixels,'--perspective-detail-pixels',[string]$PerspectiveDetailPixels)
if ($Manifest) { $args2 += @('--manifest',(Resolve-Path -LiteralPath $Manifest).Path) }
if ($ReportDir) { $args2 += @('--report-dir',$ReportDir) }
if ($CompareLegacy) { $args2 += '--compare-legacy' }
if ($FullSuite) { $args2 += '--full-suite' }
& $Sharp2Python @args2
exit $LASTEXITCODE
