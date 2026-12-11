param([switch]$Remote, [switch]$Latest, [string]$Output = '')
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path -LiteralPath $Sharp2Python)) { throw "Worker not installed: $Sharp2Python" }
$argsAudit=@("$PSScriptRoot/audit_dependencies.py",'--root',$PSScriptRoot,'--profile',$Sharp2WorkerProfile)
if ($Remote) { $argsAudit+='--remote' }
if ($Latest) { $argsAudit+='--latest' }
if ($Output) { $argsAudit+=@('--output',$Output) }
& $Sharp2Python @argsAudit
exit $LASTEXITCODE
