$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path -LiteralPath $Sharp2Python)) { throw 'External Sharp2 worker missing; run setup.ps1 first.' }
& $Sharp2Python -X faulthandler -u "$PSScriptRoot/multisource_job.py" @args
exit $LASTEXITCODE
