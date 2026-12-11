using UnrealBuildTool;
public class SplatviewerEditorTarget : TargetRules {
 public SplatviewerEditorTarget(TargetInfo Target) : base(Target) {
  Type = TargetType.Editor;
  DefaultBuildSettings = BuildSettingsVersion.Latest;
  IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
  ExtraModuleNames.Add("Splatviewer");
 }
}
