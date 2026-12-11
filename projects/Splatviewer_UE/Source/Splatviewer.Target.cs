using UnrealBuildTool;
public class SplatviewerTarget : TargetRules {
 public SplatviewerTarget(TargetInfo Target) : base(Target) {
  Type = TargetType.Game;
  DefaultBuildSettings = BuildSettingsVersion.Latest;
  IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
  ExtraModuleNames.Add("Splatviewer");
 }
}
