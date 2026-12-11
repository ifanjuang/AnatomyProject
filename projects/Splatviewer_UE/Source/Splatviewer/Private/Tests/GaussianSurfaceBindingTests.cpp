#include "GaussianSurfaceBindings.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatBindingPermutationTest,
    "Splatviewer.Physics.BindingPermutation",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSplatBindingPermutationTest::RunTest(const FString& Parameters)
{
    const TArray<int32> Source={10,-1,20,30};
    const TArray<int32> PackedToSource={3,0,2,1};
    TArray<int32> Out;
    FString Error;
    TestTrue(TEXT("Valid permutation"),FGaussianSurfaceBindings::RemapOwners(Source,PackedToSource,Out,Error));
    const TArray<int32> Expected={30,10,20,-1};
    TestTrue(TEXT("Preserves owner and unbound sentinel"),Out==Expected);
    const TArray<int32> Duplicate={3,0,0,1};
    TestFalse(TEXT("Reject duplicate source index"),FGaussianSurfaceBindings::RemapOwners(Source,Duplicate,Out,Error));
    TestTrue(TEXT("No partial replacement on rejection"),Out==Expected);
    const TArray<int32> Missing={3,0,1};
    TestFalse(TEXT("Reject incomplete permutation"),FGaussianSurfaceBindings::RemapOwners(Source,Missing,Out,Error));
    const TArray<int32> Outside={3,0,2,4};
    TestFalse(TEXT("Reject out-of-range permutation"),FGaussianSurfaceBindings::RemapOwners(Source,Outside,Out,Error));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatBindingSimilarityTest,
    "Splatviewer.Physics.BindingSimilarity",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSplatBindingSimilarityTest::RunTest(const FString& Parameters)
{
    FGaussianBindingSimilarity S;
    S.Scale=2.;
    S.Rows[0]=FVector3d(0,-1,0); S.Rows[1]=FVector3d(1,0,0); S.Rows[2]=FVector3d(0,0,1);
    S.Translation=FVector3d(.1,.2,.3);
    const FVector3d P(1,2,3);
    TestTrue(TEXT("Proper similarity"),S.IsValid());
    TestTrue(TEXT("Known locked position"),S.ToLocked(P).Equals(FVector3d(-3.9,2.2,6.3),1e-10));
    TestTrue(TEXT("Round-trip source position"),S.ToSource(S.ToLocked(P)).Equals(P,1e-10));
    S.Rows[2]=-S.Rows[2];
    TestFalse(TEXT("Reject reflected rotation"),S.IsValid());
    S.Rows[2]=-S.Rows[2]; S.Scale=0.;
    TestFalse(TEXT("Reject invalid scale"),S.IsValid());
    return true;
}
#endif
