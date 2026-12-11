using UnrealBuildTool;

public class SplatDeformationLab : ModuleRules
{
    public SplatDeformationLab(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new[] { "Core", "RHI", "RenderCore" });
        PrivateDependencyModuleNames.AddRange(new[] { "Projects" });
    }
}
