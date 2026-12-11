param([string]$SmokeImage = '', [string]$ReportDir = '', [switch]$SkipSemantic, [switch]$RequireEnhancedTopology, [ValidateSet('gradient','lm')][string]$TopologyGeometrySolver='gradient', [switch]$RequireUpdatedSharp)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path $Sharp2Python)) { throw 'External Sharp2 worker missing; run setup.ps1 first.' }
$arguments = @((Join-Path $PSScriptRoot 'validate.py'))
if ($SmokeImage) { $arguments += @('--smoke-image', $SmokeImage) }
if ($ReportDir) { $arguments += @('--report-dir', $ReportDir) }
if ($SkipSemantic) { $arguments += '--skip-semantic' }
if ($RequireEnhancedTopology) { $arguments += '--require-enhanced-topology' }
if ($RequireUpdatedSharp) { $arguments += '--require-updated-sharp' }
$arguments += @('--topology-geometry-solver', $TopologyGeometrySolver)
& $Sharp2Python @arguments
exit $LASTEXITCODE
