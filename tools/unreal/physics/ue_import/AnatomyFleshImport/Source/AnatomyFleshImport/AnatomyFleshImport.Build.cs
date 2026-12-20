using UnrealBuildTool;

public class AnatomyFleshImport : ModuleRules
{
    public AnatomyFleshImport(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PrivateDependencyModuleNames.AddRange(new[] {
            "Core", "CoreUObject", "Engine", "Json", "AssetRegistry",
            "Chaos", "ChaosFlesh", "ChaosFleshEngine", "GeometryCollectionEngine"
        });
    }
}
