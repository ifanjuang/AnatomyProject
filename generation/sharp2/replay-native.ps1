param([Parameter(Mandatory=$true)][string]$Job, [string]$ReportDir='', [switch]$Regional, [string]$SubjectMask='', [switch]$PerspectiveAudit, [ValidateSet('fast','enhanced','vr')][string]$PerspectivePreset='vr', [ValidateRange(1,8000000)][int]$PerspectiveMaxPixels=250000, [ValidateRange(0,8000000)][int]$PerspectiveDetailPixels=0, [switch]$PerspectiveAttribution, [switch]$Coherent, [string]$Sapiens='', [string]$Moge='')
$ErrorActionPreference='Stop'
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path -LiteralPath $Sharp2Python)) { throw 'External worker missing' }
if ($SubjectMask -and !$Regional) { throw 'SubjectMask requires Regional' }
if ($PerspectiveAudit -and !$Regional) { throw 'In-memory PerspectiveAudit requires Regional; use perspective_audit.py for a published candidate' }
$Job = (Resolve-Path -LiteralPath $Job).Path
if (!$ReportDir) { $ReportDir = Join-Path (Split-Path (Split-Path $Job)) ('native-7G-' + (Get-Date -Format yyyyMMdd-HHmmss) + '-' + [guid]::NewGuid().ToString('N').Substring(0,8)) }
. "$PSScriptRoot/cuda-env.ps1"
& $Sharp2Python -X faulthandler -u (Join-Path $PSScriptRoot 'gsplat_probe.py')
if ($LASTEXITCODE -ne 0) { throw 'Native raster preflight failed before geometry evaluation' }
$args2=@('-X','faulthandler','-u',(Join-Path $PSScriptRoot 'native_spatial.py'),$Job,'--output',$ReportDir,'--transport')
if ($Regional) { $args2 += '--regional' }
if ($Coherent) { $args2 += '--coherent' }
if ($Sapiens) { $args2 += @('--sapiens',(Resolve-Path -LiteralPath $Sapiens).Path) }
if ($Moge) { $args2 += @('--moge',(Resolve-Path -LiteralPath $Moge).Path) }
if ($SubjectMask) { $args2 += @('--subject-mask',(Resolve-Path -LiteralPath $SubjectMask).Path) }
if ($PerspectiveAudit) { $args2 += @('--regional-perspective','--perspective-preset',$PerspectivePreset,'--perspective-max-pixels',[string]$PerspectiveMaxPixels,'--perspective-detail-pixels',[string]$PerspectiveDetailPixels); if ($PerspectiveAttribution) { $args2 += '--perspective-attribution' } }
& $Sharp2Python @args2
exit $LASTEXITCODE
