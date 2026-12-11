#include "SpatialInteraction.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSpatialGrabTransitions,"Splatviewer.XR.GrabTransitions",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FSpatialGrabTransitions::RunTest(const FString& Parameters) {
 FSpatialInteraction I;
 FTransform Object(FQuat::Identity,FVector(100,0,0),FVector::OneVector), Out;
 FTransform L(FQuat::Identity,FVector(0,-20,0)), R(FQuat::Identity,FVector(0,20,0));
 auto Step=[&](double LG,double RG,bool LT=true,bool RT=true) {
  return I.Update(1.0/90.0,false,LT,RT,LG,RG,L,R,Object,Out);
 };
 TestFalse(TEXT("Initial grab does not move object"),Step(0,0.8));
 TestTrue(TEXT("Stationary grab solves"),Step(0,0.8));
 TestTrue(TEXT("Stationary pose preserved"),Out.Equals(Object,0.001));
 TestFalse(TEXT("Adding second hand rebases"),Step(0.8,0.8));
 TestTrue(TEXT("Two hand stationary solve"),Step(0.8,0.8));
 TestTrue(TEXT("Two hand pose preserved"),Out.Equals(Object,0.001));
 TestFalse(TEXT("Tracking loss freezes placement"),Step(0.8,0.8,true,false));
 R.SetLocation(FVector(40,20,0));
 TestFalse(TEXT("Recovery rebases without jump"),Step(0.8,0.8));
 TestTrue(TEXT("Recovered stationary solve"),Step(0.8,0.8));
 TestTrue(TEXT("Recovery preserves placement"),Out.Equals(Object,0.001));
 TestFalse(TEXT("Removing hand rebases"),Step(0,0.8));
 TestTrue(TEXT("Hysteresis retains grip"),Step(0,0.45));
 TestFalse(TEXT("Release ends manipulation"),Step(0,0.2));
 TestFalse(TEXT("Navigation restored"),I.IsBlockingNavigation());
 return true;
}
#endif
