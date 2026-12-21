using UnrealBuildTool;

public class AnatomyFleshRig : ModuleRules
{
    public AnatomyFleshRig(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine" });
        PrivateDependencyModuleNames.AddRange(new[] { "Chaos", "ChaosFlesh", "ChaosFleshEngine", "PhysicsCore" });
    }
}
