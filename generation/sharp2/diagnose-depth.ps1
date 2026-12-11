param([string]$Job)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path $Sharp2Python)) { throw 'Validated .sharp2-worker not found.' }
if (!$Job) {
    foreach ($log in (Get-ChildItem (Join-Path $PSScriptRoot 'worker_logs') -Filter '*.log' -File | Sort-Object LastWriteTime -Descending)) {
        $line=Get-Content -LiteralPath $log.FullName | Where-Object {$_ -like 'SHARP2_RESULT=*'} | Select-Object -Last 1
        if ($line) {
            $candidate=$line.Substring('SHARP2_RESULT='.Length).Trim()
            if ((Test-Path -LiteralPath (Join-Path $candidate 'animation.json')) -and (Test-Path -LiteralPath (Join-Path $candidate 'PLY')) -and (Test-Path -LiteralPath (Join-Path $candidate 'cache/depth_manifest.json'))) { $Job=$candidate; break }
        }
    }
}
if (!$Job) { throw 'No completed cached job found. Specify -Job explicitly.' }
& $Sharp2Python (Join-Path $PSScriptRoot 'depth_report.py') $Job
exit $LASTEXITCODE
