$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path $Sharp2Python)) { throw 'External Sharp2 worker missing; run setup.ps1 first.' }
& $Sharp2Python "$PSScriptRoot/engine.py" @args
exit $LASTEXITCODE
