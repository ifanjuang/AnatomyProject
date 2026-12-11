#include "SplatAutoFace.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatAutoFaceTest,"Splatviewer.XR.AutoFace",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FSplatAutoFaceTest::RunTest(const FString& Parameters) {
 const FTransform Rig(FQuat::Identity,FVector(10,20,0));
 const FVector Eye(30,40,170), Forward(1,0,0), Target(30,140,170);
 FTransform Out;
 TestTrue(TEXT("Face side target"),FSplatAutoFace::Compute(Rig,Eye,Forward,Target,Out));
 TestTrue(TEXT("Eye pivot preserved"),Out.TransformPosition(Rig.InverseTransformPosition(Eye)).Equals(Eye,1.e-6));
 TestTrue(TEXT("Forward aligns horizontally"),Out.GetRotation().RotateVector(Forward).Equals(FVector(0,1,0),1.e-6));
 TestTrue(TEXT("Up unchanged"),Out.GetRotation().RotateVector(FVector::UpVector).Equals(FVector::UpVector,1.e-6));
 TestFalse(TEXT("No undefined vertical aim"),FSplatAutoFace::Compute(Rig,Eye,Forward,Eye+FVector(0,0,100),Out));
 return true;
}
#endif
