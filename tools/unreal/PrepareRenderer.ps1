[CmdletBinding()]
param(
 [Parameter(Mandatory)][ValidateSet('guwinston','opensplat4d','nanogs','gaussfx','starlightgs')][string]$Candidate,
 [Parameter(Mandatory)][string]$LabRoot,
 [switch]$WithBindingMapping,
 [switch]$WithAsyncPreparation,
 [switch]$WithGpuStaticCache,
 [switch]$WithDeformationLab,
 [switch]$WithRadixBridge,
 [switch]$WithFleshInteraction,
 [string]$PythonExe='python'
)
$ErrorActionPreference='Stop'
if ($WithGpuStaticCache -and -not $WithAsyncPreparation) { throw 'GPU static cache requires -WithAsyncPreparation' }
if ($WithAsyncPreparation -and $Candidate -ne 'guwinston') { throw 'Async preparation requires pinned Guwinston' }
if ($WithRadixBridge -and ($Candidate -ne 'guwinston' -or -not $WithDeformationLab)) { throw 'Radix bridge requires Guwinston and -WithDeformationLab' }
if ($WithBindingMapping -and $Candidate -ne 'guwinston') { throw 'Binding mapping is qualified only for the pinned Guwinston source patch' }
$source=(Resolve-Path "$PSScriptRoot/../../projects/Splatviewer_UE").Path
$manifest=Get-Content "$source/RendererCandidates.json" -Raw | ConvertFrom-Json
$c=$manifest.candidates | Where-Object id -eq $Candidate
$lab=[IO.Path]::GetFullPath($LabRoot)
$repo=(Resolve-Path "$PSScriptRoot/../..").Path
if ($lab.TrimEnd('\') -eq $repo.TrimEnd('\') -or $lab.StartsWith($repo.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Lab must be outside repository' }
$dest=Join-Path $lab $Candidate
if (Test-Path $dest) { throw "Lab already exists: $dest" }
New-Item -ItemType Directory -Path $dest -Force | Out-Null
$checkout=Join-Path $dest 'upstream'
& git clone --no-checkout $c.repository $checkout
if ($LASTEXITCODE -ne 0) { throw 'Clone failed' }
& git -C $checkout checkout --detach $c.commit
if ($LASTEXITCODE -ne 0) { throw 'Checkout failed' }
$actual=(& git -C $checkout rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $actual -ne $c.commit) { throw 'Revision mismatch' }
$project=Join-Path $dest 'project'
New-Item -ItemType Directory -Path $project | Out-Null
foreach ($item in @('Splatviewer.uproject','Source','Config','Shaders')) {
 Copy-Item -LiteralPath (Join-Path $source $item) -Destination $project -Recurse
}
$pluginSource=Join-Path $checkout $c.pluginPath
$descriptor=@(Get-ChildItem -LiteralPath $pluginSource -Filter '*.uplugin' -File)
if ($descriptor.Count -ne 1) { throw 'Expected one plugin descriptor' }
$plugins=Join-Path $project 'Plugins'
New-Item -ItemType Directory -Path $plugins | Out-Null
if ($WithDeformationLab) {
 Copy-Item -LiteralPath (Join-Path $source 'Plugins/SplatDeformationLab') -Destination $plugins -Recurse
}
if ($WithFleshInteraction) {
 Copy-Item -LiteralPath (Join-Path $source 'Plugins/AnatomyFleshRig') -Destination $plugins -Recurse
}
$pluginDest=Join-Path $plugins $descriptor[0].BaseName
New-Item -ItemType Directory -Path $pluginDest | Out-Null
Get-ChildItem -LiteralPath $pluginSource -Force | Where-Object { $_.Name -notin @('.git','Binaries','Intermediate','Saved','DerivedDataCache') } | Copy-Item -Destination $pluginDest -Recurse -Force
if ($WithAsyncPreparation) {
 $asyncArgs=@("$PSScriptRoot/physics/patch_guwinston_async.py",$pluginDest)
 if ($WithBindingMapping) { $asyncArgs += "--with-binding-mapping" }
 & $PythonExe @asyncArgs
 if ($LASTEXITCODE -ne 0) { throw 'Pinned async preparation patch failed; discard this lab copy' }
}
if ($WithGpuStaticCache) {
 & $PythonExe "$PSScriptRoot/physics/patch_guwinston_gpu_cache.py" $pluginDest
 if ($LASTEXITCODE -ne 0) { throw 'Pinned GPU static cache patch failed; discard this lab copy' }
}
if ($WithBindingMapping -and -not $WithAsyncPreparation) {
 & $PythonExe "$PSScriptRoot/physics/patch_guwinston_mapping.py" $pluginDest
 if ($LASTEXITCODE -ne 0) { throw 'Pinned binding-mapping patch failed; discard this lab copy' }
}
if ($WithRadixBridge) {
 & $PythonExe "$PSScriptRoot/physics/patch_guwinston_radix.py" $pluginDest (Join-Path $plugins 'SplatDeformationLab')
 if ($LASTEXITCODE -ne 0) { throw 'Pinned radix bridge failed; discard this lab copy' }
}
$projectFile=Join-Path $project 'Splatviewer.uproject'
$p=Get-Content $projectFile -Raw | ConvertFrom-Json
$p.Plugins=@($p.Plugins | Where-Object Name -ne $descriptor[0].BaseName)+@([pscustomobject]@{Name=$descriptor[0].BaseName;Enabled=$true})
if ($WithDeformationLab) {
 $p.Plugins=@($p.Plugins | Where-Object Name -ne 'SplatDeformationLab')+@([pscustomobject]@{Name='SplatDeformationLab';Enabled=$true})
}
if ($WithFleshInteraction) {
 $p.Plugins=@($p.Plugins | Where-Object Name -ne 'AnatomyFleshRig')+@([pscustomobject]@{Name='AnatomyFleshRig';Enabled=$true})
}
[IO.File]::WriteAllText($projectFile,($p | ConvertTo-Json -Depth 20),[Text.UTF8Encoding]::new($false))
$c | ConvertTo-Json -Depth 10 | Set-Content (Join-Path $dest 'candidate.json') -Encoding UTF8
Write-Output $projectFile
