param([string]$Image='Q:\Inputs\SubjectB\portrait_b_full.jpg',[double]$MaxMP=4,[ValidateSet('s','b','l','h')][string]$Model='l',[int]$Budget=2500000,[double]$FocalPx=0,[double]$EquivalentMM=0,[switch]$Refine,[double]$RenderMP=1)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/worker-env.ps1"
if (!(Test-Path $Sharp2Python)) { throw 'Validated .sharp2-worker not found.' }
$c=[Globalization.CultureInfo]::InvariantCulture
$argv=@('-u',"$PSScriptRoot/benchmark_photo.py",$Image,'--max-mp',$MaxMP.ToString($c),'--model',$Model,'--budget',"$Budget",'--focal-px',$FocalPx.ToString($c),'--equivalent-mm',$EquivalentMM.ToString($c),'--render-mp',$RenderMP.ToString($c))
if ($Refine) {$argv+='--refine'}
& $Sharp2Python @argv
exit $LASTEXITCODE
