#include "SplatActiveAssetInfo.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatActiveAssetInfoTest,"Splatviewer.Library.ActiveAssetInspector",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FSplatActiveAssetInfoTest::RunTest(const FString& Parameters) {
 FSplatActiveAssetInfo Info;
 TestFalse(TEXT("No active asset permits frame controls"),Info.CanStepFrame(1));
 TestEqual(TEXT("Unknown GPU payload retained"),Info.GpuBytes,int64(-1));
 Info.Representation=ESplatActiveRepresentation::StaticPly; Info.FrameIndex=0; Info.FrameCount=1;
 TestFalse(TEXT("Static PLY has no sequence actions"),Info.IsSequence());
 Info.Representation=ESplatActiveRepresentation::PlySequence; Info.FrameCount=3;
 TestTrue(TEXT("First sequence frame permits advancing"),Info.CanStepFrame(1));
 TestFalse(TEXT("No implicit wrapping in manual navigation"),Info.CanStepFrame(-1));
 Info.FrameIndex=1; Info.bPending=true;
 TestFalse(TEXT("Pending frame blocks previous"),Info.CanStepFrame(-1));
 TestFalse(TEXT("Pending frame blocks next"),Info.CanStepFrame(1));
 Info.bPending=false; Info.FrameIndex=2;
 TestFalse(TEXT("Last frame has no next"),Info.CanStepFrame(1));
 TestTrue(TEXT("Last frame allows previous"),Info.CanStepFrame(-1));
 TestFalse(TEXT("Invalid delta is rejected"),Info.CanStepFrame(MAX_int32));
 Info.Representation=ESplatActiveRepresentation::ObservedMesh;
 TestFalse(TEXT("Mesh does not inherit old frame controls"),Info.CanStepFrame(-1));
 return true;
}
#endif
