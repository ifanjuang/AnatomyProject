param([Parameter(Mandatory=$true)][string]$Job,[Parameter(Mandatory=$true)][string]$ReportDir,[ValidateRange(1,1100000)][int]$MaxPixels=250000)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path -LiteralPath $Sharp2Python)) { throw 'External worker missing' }
. "$PSScriptRoot/cuda-env.ps1"
& $Sharp2Python -X faulthandler -u (Join-Path $PSScriptRoot 'gsplat_probe.py')
if ($LASTEXITCODE -ne 0) { throw 'Native raster preflight failed' }
& $Sharp2Python -X faulthandler -u (Join-Path $PSScriptRoot 'layer_role_audit.py') $Job --output $ReportDir --max-pixels $MaxPixels
exit $LASTEXITCODE
