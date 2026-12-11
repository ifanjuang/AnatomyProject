param([string]$SmokeImage='', [string]$ReportDir='', [switch]$CpuOnly, [switch]$FullSuite, [switch]$NativeTransport, [switch]$PerspectiveAudit, [ValidateSet('fast','enhanced','vr','custom')][string]$PerspectivePreset='vr', [double]$PerspectiveMaxAngle=0, [int]$PerspectiveExtraViews=-1, [int]$PerspectiveMaxPixels=250000)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path -LiteralPath $Sharp2Python)) { throw 'External Sharp2 worker missing; run setup.ps1 first.' }
if (!$CpuOnly) { . "$PSScriptRoot/cuda-env.ps1" }
$arguments = @('-X','faulthandler','-u',(Join-Path $PSScriptRoot 'qualify_multisource.py'))
if ($SmokeImage) { $arguments += @('--smoke-image',$SmokeImage) }
if ($ReportDir) { $arguments += @('--report-dir',$ReportDir) }
if ($CpuOnly) { $arguments += '--cpu-only' }
if ($FullSuite) { $arguments += '--full-suite' }
if ($NativeTransport) { $arguments += '--native-transport' }
if ($PerspectiveAudit) {
    $arguments += @('--perspective-audit','--perspective-preset',$PerspectivePreset,'--perspective-max-pixels',([string]$PerspectiveMaxPixels))
    if ($PSBoundParameters.ContainsKey('PerspectiveMaxAngle')) { $arguments += @('--perspective-max-angle',$PerspectiveMaxAngle.ToString([Globalization.CultureInfo]::InvariantCulture)) }
    if ($PSBoundParameters.ContainsKey('PerspectiveExtraViews')) { $arguments += @('--perspective-extra-views',([string]$PerspectiveExtraViews)) }
}
& $Sharp2Python @arguments
exit $LASTEXITCODE
