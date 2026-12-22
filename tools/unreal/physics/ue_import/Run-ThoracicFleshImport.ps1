[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$EngineRoot,
    [Parameter(Mandatory)][string]$WorkDir,
    [string]$InputPath = "$PSScriptRoot/flesh-input.json",
    [switch]$RunGravity
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$engine = (Resolve-Path -LiteralPath $EngineRoot).Path
$source = (Resolve-Path -LiteralPath $InputPath).Path
$version = Get-Content -Raw -LiteralPath (Join-Path $engine 'Engine/Build/Build.version') | ConvertFrom-Json
if ($version.MajorVersion -ne 5 -or $version.MinorVersion -ne 9) {
    throw 'The Flesh import pilot targets Unreal Engine 5.9.'
}
$build = (Resolve-Path -LiteralPath (Join-Path $engine 'Engine/Build/BatchFiles/Build.bat')).Path
$editor = (Resolve-Path -LiteralPath (Join-Path $engine 'Engine/Binaries/Win64/UnrealEditor-Cmd.exe')).Path
$plugin = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'AnatomyFleshImport')).Path
$work = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($WorkDir)
if (Test-Path -LiteralPath $work) {
    throw "Choose a new host directory. The supplied path exists: $work"
}

$hostSource = Join-Path $work 'Source/AnatomyFleshHost'
$plugins = Join-Path $work 'Plugins'
[void][System.IO.Directory]::CreateDirectory($hostSource)
[void][System.IO.Directory]::CreateDirectory($plugins)
Copy-Item -LiteralPath $plugin -Destination $plugins -Recurse
$localInput = Join-Path $work 'flesh-input.json'
Copy-Item -LiteralPath $source -Destination $localInput
$inputHash = (Get-FileHash -LiteralPath $localInput -Algorithm SHA256).Hash

$project = Join-Path $work 'AnatomyFleshHost.uproject'
Set-Content -LiteralPath $project -Encoding Ascii -Value @'
{
  "FileVersion": 3,
  "EngineAssociation": "5.9",
  "Modules": [{ "Name": "AnatomyFleshHost", "Type": "Runtime", "LoadingPhase": "Default" }],
  "Plugins": [{ "Name": "AnatomyFleshImport", "Enabled": true }]
}
'@

Set-Content -LiteralPath (Join-Path $work 'Source/AnatomyFleshHostEditor.Target.cs') -Encoding Ascii -Value @'
using UnrealBuildTool;
public class AnatomyFleshHostEditorTarget : TargetRules
{
    public AnatomyFleshHostEditorTarget(TargetInfo Target) : base(Target)
    {
        Type = TargetType.Editor;
        DefaultBuildSettings = BuildSettingsVersion.Latest;
        IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
        ExtraModuleNames.Add("AnatomyFleshHost");
    }
}
'@

Set-Content -LiteralPath (Join-Path $hostSource 'AnatomyFleshHost.Build.cs') -Encoding Ascii -Value @'
using UnrealBuildTool;
public class AnatomyFleshHost : ModuleRules
{
    public AnatomyFleshHost(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PrivateDependencyModuleNames.Add("Core");
    }
}
'@

Set-Content -LiteralPath (Join-Path $hostSource 'AnatomyFleshHost.cpp') -Encoding Ascii -Value @'
#include "Modules/ModuleManager.h"
IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, AnatomyFleshHost, "AnatomyFleshHost");
'@

$buildLog = Join-Path $work 'UBT.log'
Push-Location -LiteralPath (Split-Path -LiteralPath $build)
try {
    & $build AnatomyFleshHostEditor Win64 Development "-Project=$project" -WaitMutex "-Log=$buildLog" | Out-Host
    $buildExit = $LASTEXITCODE
} finally {
    Pop-Location
}
if ($buildExit -ne 0) { throw "Unreal build failed ($buildExit). Host: $work. UBT log if created: $buildLog" }

$common = @($project, '-run=AnatomyFleshImport', '-FleshInput=flesh-input.json',
    '-FleshPackage=/Game/Diagnostics/ThoracicFixedWall', '-unattended', '-nop4', '-nosplash', '-nullrhi', '-stdout')
$stages = @(
    @{ Report = 'import.json'; Name = 'created_asset'; Args = @() },
    @{ Report = 'readback.json'; Name = 'reloaded_asset'; Args = @('-VerifyOnly') }
)
if ($RunGravity) {
    $stages += @(
        @{ Report = 'gravity-off.json'; Trace = 'gravity-off.csv'; Name = 'gravity_off'; Args = @('-VerifyOnly', '-GravityOff', '-GravityTrace=gravity-off.csv') },
        @{ Report = 'gravity-on.json'; Trace = 'gravity-on.csv'; Name = 'gravity_on'; Args = @('-VerifyOnly', '-GravityOn', '-GravityTrace=gravity-on.csv') }
    )
}
foreach ($stage in $stages) {
    $arguments = $common + "-FleshReport=$($stage.Report)" + $stage.Args
    & $editor @arguments | Out-Host
    $exitCode = $LASTEXITCODE
    $reportPath = Join-Path $work $stage.Report
    if ($exitCode -ne 0 -or !(Test-Path -LiteralPath $reportPath -PathType Leaf)) {
        throw "UE stage $($stage.Name) failed ($exitCode). Report: $reportPath"
    }
    $report = Get-Content -Raw -LiteralPath $reportPath | ConvertFrom-Json
    if ($report.schema -ne 'gs.flesh_fixed_wall_readback.v1' -or $report.stage -ne $stage.Name -or !$report.passed) {
        throw "UE stage $($stage.Name) did not pass. Report: $reportPath"
    }
    if ($stage.ContainsKey('Trace') -and (!$report.gravity_smoke.passed -or
        !(Test-Path -LiteralPath (Join-Path $work $stage.Trace) -PathType Leaf))) {
        throw "UE stage $($stage.Name) did not produce a verified trace. Report: $reportPath"
    }
}
if ((Get-FileHash -LiteralPath $localInput -Algorithm SHA256).Hash -ne $inputHash) {
    throw 'The copied input changed during import or readback.'
}

Write-Output (Join-Path $work 'readback.json')
if ($RunGravity) {
    Write-Output (Join-Path $work 'gravity-off.json')
    Write-Output (Join-Path $work 'gravity-on.json')
}
