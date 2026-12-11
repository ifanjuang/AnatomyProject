#include "SplatPrefetchPolicy.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatPrefetchPolicyTest,"Splatviewer.Streaming.NeighborPolicy",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FSplatPrefetchPolicyTest::RunTest(const FString& Parameters) {
 const auto Forward=FSplatPrefetchPolicy::Neighbors(0,5,1,4);
 const TArray<int32> A={1,4,2,3};
 TestTrue(TEXT("Forward with wrap"),Forward==A);
 const TArray<int32> B={4,1,3,2};
 TestTrue(TEXT("Reverse direction biased"),FSplatPrefetchPolicy::Neighbors(0,5,-1,4)==B);
 const auto Two=FSplatPrefetchPolicy::Neighbors(0,2,1,16);
 TestTrue(TEXT("Two assets only one neighbor"),Two.Num()==1 && Two[0]==1);
 TestTrue(TEXT("Static single entry"),FSplatPrefetchPolicy::Neighbors(0,1,1,4).IsEmpty());
 TestTrue(TEXT("Invalid index"),FSplatPrefetchPolicy::Neighbors(-1,5,1,4).IsEmpty());
 TestEqual(TEXT("Hard metadata scan cap"),FSplatPrefetchPolicy::Neighbors(0,1000,1,1000).Num(),16);
 return true;
}
#endif
