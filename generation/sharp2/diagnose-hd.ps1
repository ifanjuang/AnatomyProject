param([Parameter(Mandatory=$true)][string]$Job,[switch]$Gsplat,[switch]$RefineDirect,[int]$Steps=12,[double]$MaxMP=1)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path $Sharp2Python)) { throw 'Validated .sharp2-worker not found. Do not use LichtFeld .venv.' }
$Job=(Resolve-Path -LiteralPath $Job).Path
$report=Join-Path $PSScriptRoot ('validation_reports/hd-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+([guid]::NewGuid().ToString('N').Substring(0,8)))
New-Item -ItemType Directory -Path $report -Force | Out-Null
function Invoke-Check([string]$File,[string[]]$Arguments) {
    # Capture native stderr without PowerShell treating it as a terminating error.
    $ErrorActionPreference='Continue'
    & $Sharp2Python @Arguments 2>&1 | Out-File -FilePath (Join-Path $report $File) -Encoding utf8
    $code=$LASTEXITCODE
    Get-Content (Join-Path $report $File) -Tail 30 | Out-Host
    Write-Host "$File exit=$code"
    return $code
}
# Audit all original PLY exports in job, not any refinements below it.
$ply=Join-Path $Job 'PLY'
if (!(Test-Path $ply)) { throw "Missing PLY folder: $ply" }
$audit=Invoke-Check '01-ply.log' @('-u','ply_audit.py',$ply,'--output',(Join-Path $report 'ply.json'))
if ($audit -ne 0) { throw "PLY audit failed. See $report" }
if ($Gsplat -or $RefineDirect) {
    $probe=Invoke-Check '02-gsplat.log' @('-u','gsplat_probe.py')
    if ($probe -ne 0) { throw "gsplat GPU probe failed. No packages modified. See $report" }
}
if ($RefineDirect) {
    $mp=$MaxMP.ToString([Globalization.CultureInfo]::InvariantCulture)
    $refine=Invoke-Check '03-refinement.log' @('-u','refine_direct.py',$Job,'--steps',"$Steps",'--max-mp',$mp)
    if ($refine -ne 0) { throw "Refinement pilot failed; original PLY untouched. See $report" }
}
Write-Host "HD checks completed: $report"
