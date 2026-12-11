param([Parameter(Mandatory=$true)][string]$Job,[int]$Budget=2500000)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path $Sharp2Python)) { throw 'Validated .sharp2-worker not found.' }
& $Sharp2Python "$PSScriptRoot/compare_surface.py" $Job --budget $Budget
exit $LASTEXITCODE
