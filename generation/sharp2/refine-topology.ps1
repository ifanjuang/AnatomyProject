param([Parameter(Mandatory=$true)][string]$Job,[ValidateSet('split','merge')][string]$Operation='split',[ValidateRange(1,4096)][int]$MaxEdits=128,[double]$MaxMP=1,[ValidateRange(0.001,0.8)][double]$SplitFraction=0.5,[ValidateSet('adaptive','shared')][string]$ChildNormals='adaptive',[ValidateSet('fixed','adaptive','multisource')][string]$SplitPlacement='fixed',[string]$NormalMap,[switch]$Contextual,[ValidateRange(1,64)][int]$FitSteps=12,[ValidateSet('adam','direct','cached')][string]$ColorSolver='adam',[switch]$LossAware,[ValidateRange(0,4096)][int]$MaxNew,[ValidateRange(1,32)][int]$LocalGroups=8,[double]$ChildCost=1e-8,[switch]$GeometryRefine,[switch]$Enhanced,[ValidateSet('gradient','lm')][string]$GeometrySolver='gradient')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path $Sharp2Python)) { throw 'Validated .sharp2-worker not found.' }
$Job=(Resolve-Path -LiteralPath $Job).Path
& $Sharp2Python -u "$PSScriptRoot/gsplat_probe.py"
if ($LASTEXITCODE -ne 0) { throw 'gsplat GPU probe failed; base PLY untouched.' }
$mp=$MaxMP.ToString([Globalization.CultureInfo]::InvariantCulture)
$fraction=$SplitFraction.ToString([Globalization.CultureInfo]::InvariantCulture)
$args2=@($Job,"--operation",$Operation,"--max-mp",$mp,"--max-edits",$MaxEdits,"--split-fraction",$fraction,"--child-normals",$ChildNormals,"--split-placement",$SplitPlacement)
if ($Contextual) { $args2+=@("--contextual","--fit-steps",$FitSteps,"--color-solver",$ColorSolver) }
if (!$Contextual -and $ColorSolver -ne 'adam') { throw 'ColorSolver requires Contextual.' }
if ($LossAware) {
    if (!$Contextual) { throw 'LossAware requires Contextual.' }
    $args2+=@('--loss-aware','--local-groups',$LocalGroups,'--child-cost',$ChildCost.ToString([Globalization.CultureInfo]::InvariantCulture))
    if ($PSBoundParameters.ContainsKey('MaxNew')) { $args2+=@('--max-new',$MaxNew) }
} elseif ($PSBoundParameters.ContainsKey('MaxNew') -or $PSBoundParameters.ContainsKey('LocalGroups') -or $PSBoundParameters.ContainsKey('ChildCost')) { throw 'Local settings require LossAware.' }
if (!$GeometryRefine -and $GeometrySolver -ne 'gradient') { throw 'GeometrySolver requires GeometryRefine.' }
if ($GeometryRefine) { if (!$LossAware) { throw 'GeometryRefine requires LossAware.' }; $args2+=@('--geometry-refine','--geometry-solver',$GeometrySolver) }
if ($Enhanced) { $args2+=@("--enhanced") }
if ($NormalMap) { $args2+=@("--normal-map",(Resolve-Path -LiteralPath $NormalMap).Path) }
& $Sharp2Python -u "$PSScriptRoot/refine_topology.py" @args2
if ($LASTEXITCODE -ne 0) { throw 'Topology refinement failed; base PLY untouched.' }
