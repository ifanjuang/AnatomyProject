#include "SpatialInteraction.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSpatialSolverRegression,"Splatviewer.XR.SolverRegression",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FSpatialSolverRegression::RunTest(const FString& Parameters) {
 FSpatialGrabSolver S;
 FTransform O(FQuat::Identity,FVector(100,0,0),FVector::OneVector), Out;
 FTransform L(FQuat::Identity,FVector(0,-20,0)), R(FQuat::Identity,FVector(0,20,0));
 TestTrue(TEXT("Begin two"),S.BeginTwo(L,R,O));
 for(int32 I=1;I<=360;++I) {
  FQuat Q(FVector::UpVector,FMath::DegreesToRadians(double(I)));
  FTransform A(Q,Q.RotateVector(L.GetLocation())), B(Q,Q.RotateVector(R.GetLocation()));
  if (!TestTrue(TEXT("Continuous rotation"),S.SolveTwo(A,B,Out))) break;
  TestTrue(TEXT("Expected orientation"),Out.GetRotation().Equals(Q,0.001));
  TestTrue(TEXT("Expected orbit"),Out.GetLocation().Equals(Q.RotateVector(O.GetLocation()),0.01));
 }
 TestFalse(TEXT("Coincident hands rejected"),S.SolveTwo(L,L,Out));
 S.BeginOne(L,O);
 FTransform M=L; M.AddToTranslation(FVector(10,0,0));
 TestTrue(TEXT("One hand translation"),S.SolveOne(M,Out));
 TestTrue(TEXT("Translation is one to one"),Out.GetLocation().Equals(FVector(110,0,0),0.001));
 FAdaptivePoseFilter F;
 TestTrue(TEXT("First sample"),F.Update(L,1.0/90.0,Out));
 M.SetLocation(FVector(10000,0,0));
 TestFalse(TEXT("Tracking teleport rejected"),F.Update(M,1.0/90.0,Out));
 return true;
}
#endif
