param([Parameter(Mandatory=$true)][string]$Job)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path $Sharp2Python)) { throw 'Validated .sharp2-worker not found.' }
& $Sharp2Python "$PSScriptRoot/compare_cached.py" $Job
exit $LASTEXITCODE
