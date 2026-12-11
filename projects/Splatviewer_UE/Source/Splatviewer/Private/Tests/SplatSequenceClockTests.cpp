#include "SplatSequenceClock.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatSequenceClockTest,"Splatviewer.Streaming.SequenceClock",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FSplatSequenceClockTest::RunTest(const FString& Parameters) {
 FSplatSequenceClock C;
 TestFalse(TEXT("Static asset not playable"),C.Start(30.,1));
 TestFalse(TEXT("Invalid rate"),C.Start(0.,3));
 TestTrue(TEXT("Start sequence"),C.Start(20.,3));
 C.Advance(.02);
 TestFalse(TEXT("Early prepared frame waits"),C.IsDue());
 C.Advance(.04);
 TestTrue(TEXT("Due after requested period"),C.IsDue());
 C.Advance(10.);
 C.Submitted();
 TestFalse(TEXT("No burst after a stall"),C.IsDue());
 TestEqual(TEXT("Loop at last frame"),FSplatSequenceClock::Next(2,3),0);
 TestEqual(TEXT("Missing current frame"),FSplatSequenceClock::Next(-1,3),INDEX_NONE);
 C.Stop(); C.Advance(1.);
 TestFalse(TEXT("Pause cannot submit"),C.IsDue());
 return true;
}
#endif
