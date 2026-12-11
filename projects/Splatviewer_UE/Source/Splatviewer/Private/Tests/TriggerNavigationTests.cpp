#include "TriggerNavigation.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FTriggerNavigationTest,"Splatviewer.XR.TriggerNavigation",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FTriggerNavigationTest::RunTest(const FString& Parameters) {
 FTriggerNavigation N;
 FTransform Rig=FTransform::Identity, Out;
 FTransform Hand(FQuat::Identity,FVector(30,10,20));
 TestFalse(TEXT("Press captures pivot"),N.Update(Rig,Hand,15,Out));
 const FVector Pivot=Hand.GetLocation();
 Hand.SetLocation(FVector(40,20,30));
 Hand.SetRotation(FQuat(FVector::UpVector,FMath::DegreesToRadians(10.0)));
 TestTrue(TEXT("Translate below threshold"),N.Update(Rig,Hand,15,Out));
 TestTrue(TEXT("XYZ inverse translation"),Out.GetLocation().Equals(FVector(-10,-10,-10),1.e-6));
 TestTrue(TEXT("No rotation below limit"),Out.GetRotation().Equals(FQuat::Identity,1.e-6));
 Rig=Out;
 Hand.SetRotation(FQuat(FVector::UpVector,FMath::DegreesToRadians(20.0)));
 TestTrue(TEXT("Cross threshold"),N.Update(Rig,Hand,15,Out));
 TestTrue(TEXT("No rotation snap"),Out.Equals(Rig,1.e-6));
 Rig=Out;
 Hand.SetRotation((FQuat(FVector::ForwardVector,.2)*FQuat(FVector::UpVector,.5)).GetNormalized());
 TestTrue(TEXT("Rotate freely in 3D"),N.Update(Rig,Hand,15,Out));
 TestFalse(TEXT("Rotation enabled"),Out.GetRotation().Equals(Rig.GetRotation(),1.e-6));
 TestTrue(TEXT("Controller remains fixed world pivot"),Out.TransformPosition(Hand.GetLocation()).Equals(Pivot,1.e-6));
 N.Reset();
 TestFalse(TEXT("Release and repress rebases"),N.Update(Out,Hand,15,Rig));
 return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSmoothedTriggerNavigationTest,"Splatviewer.XR.TriggerDamping",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FSmoothedTriggerNavigationTest::RunTest(const FString& Parameters) {
 FSmoothedTriggerNavigation N;
 FTransform Rig=FTransform::Identity, Out;
 FTransform Hand(FQuat::Identity,FVector(30,10,20));
 const FVector Pivot=Hand.GetLocation();
 const double Dt=1./90.;
 auto Step=[&](double StepDt=1./90.) {
  const auto Result=N.Update(Rig,Hand,StepDt,2.,6.,4.,Out);
  if (Result==ETriggerMotionResult::Applied) Rig=Out;
  return Result;
 };
 TestTrue(TEXT("Capture has no motion"),Step()==ETriggerMotionResult::Captured);
 Hand.SetLocation(Pivot+FVector(1,0,0));
 TestTrue(TEXT("Small gesture filtered"),Step()==ETriggerMotionResult::Applied);
 TestTrue(TEXT("Smooth first displacement"),Rig.GetLocation().X<0 && Rig.GetLocation().X> -1.);
 for (int32 I=0;I<90;++I) Step();
 TestTrue(TEXT("Settles without overshoot"),Rig.GetLocation().Equals(FVector(-1,0,0),1.e-5));
 Hand.SetRotation(FQuat(FVector::UpVector,FMath::DegreesToRadians(1.)));
 for (int32 I=0;I<45;++I) Step();
 TestFalse(TEXT("Subthreshold rotation stays locked"),N.Solver.bRotation);
 Hand.SetRotation(FQuat(FVector::UpVector,FMath::DegreesToRadians(3.)));
 bool bEntered=false;
 for (int32 I=0;I<90;++I) {
  const FQuat Previous=Rig.GetRotation();
  Step();
  if (N.Solver.bRotation) {
   bEntered=true;
   TestTrue(TEXT("Minimal angular threshold has no entry jump"),Rig.GetRotation().Equals(Previous,1.e-6));
   break;
  }
 }
 TestTrue(TEXT("Three-degree gesture activates rotation"),bEntered);
 Hand.SetRotation(FQuat(FVector::UpVector,FMath::DegreesToRadians(8.)));
 for (int32 I=0;I<90;++I) Step();
 TestTrue(TEXT("Rotation follows after threshold"),Rig.GetRotation().AngularDistance(FQuat::Identity)>.03);
 TestTrue(TEXT("Filtered controller retains shared pivot"),Rig.TransformPosition(N.Filter.Position).Equals(Pivot,1.e-5));
 const FTransform Before=Rig;
 N.Reset();
 TestTrue(TEXT("Repress captures current pose"),Step()==ETriggerMotionResult::Captured);
 TestTrue(TEXT("Repress has no residual motion"),Rig.Equals(Before,1.e-6));
 Hand.SetLocation(Pivot+FVector(500,0,0));
 TestTrue(TEXT("Tracking discontinuity rejected"),Step()==ETriggerMotionResult::Rejected);
 TestFalse(TEXT("Rejection clears gesture"),N.Solver.bActive);
 TestTrue(TEXT("Frame hitch rejected"),Step(.2)==ETriggerMotionResult::Rejected);
 // Exact exponential response for a stationary cutoff is frame-rate invariant.
 FAdaptivePoseFilter F;
 F.bExponentialResponse=true;
 const double A=F.ResponseAlpha(6.,Dt);
 TestTrue(TEXT("Exponential half-step composition"),FMath::IsNearlyEqual(A,1.-FMath::Square(1.-F.ResponseAlpha(6.,Dt*.5)),1.e-12));
 return true;
}
#endif
