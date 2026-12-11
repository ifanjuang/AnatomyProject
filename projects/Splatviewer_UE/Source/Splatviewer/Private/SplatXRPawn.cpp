#include "SplatXRPawn.h"
#include "SplatAutoFace.h"
#include "SplatLabGameMode.h"
#include "Camera/CameraComponent.h"
#include "Components/InputComponent.h"
#include "Components/SceneComponent.h"
#include "MotionControllerComponent.h"
#include "HeadMountedDisplayFunctionLibrary.h"
#include "Engine/World.h"
#include "DrawDebugHelpers.h"
#include "Misc/Paths.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformTime.h"
#include "GameFramework/WorldSettings.h"

ASplatXRPawn::ASplatXRPawn() {
 PrimaryActorTick.bCanEverTick=true;
 RootComponent=CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
 TrackingOrigin=CreateDefaultSubobject<USceneComponent>(TEXT("TrackingOrigin"));
 TrackingOrigin->SetupAttachment(RootComponent);
 Camera=CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
 Camera->SetupAttachment(TrackingOrigin);
 Camera->bLockToHmd=true;
 Camera->bUsePawnControlRotation=false;
 LeftController=CreateDefaultSubobject<UMotionControllerComponent>(TEXT("LeftController"));
 LeftController->SetupAttachment(TrackingOrigin);
 LeftController->SetTrackingMotionSource(FName(TEXT("Left")));
 RightController=CreateDefaultSubobject<UMotionControllerComponent>(TEXT("RightController"));
 RightController->SetupAttachment(TrackingOrigin);
 RightController->SetTrackingMotionSource(FName(TEXT("Right")));
}
void ASplatXRPawn::BeginPlay() {
 Super::BeginPlay();
 bLegacyXRControls=FParse::Param(FCommandLine::Get(),TEXT("LegacyXRControls"));
 AddTickPrerequisiteComponent(LeftController);
 AddTickPrerequisiteComponent(RightController);
 UHeadMountedDisplayFunctionLibrary::SetTrackingOrigin(EHMDTrackingOrigin::Floor);
 UHeadMountedDisplayFunctionLibrary::SetWorldToMetersScale(this,100.0f);
 if (IsLocallyControlled() && FParse::Param(FCommandLine::Get(),TEXT("CaptureHands"))) StartHandCapture();
}

void ASplatXRPawn::SetupPlayerInputComponent(UInputComponent* Input) {
 Super::SetupPlayerInputComponent(Input);
 Input->BindAxis(TEXT("XRLeftTrigger"),this,&ASplatXRPawn::SetLeftTrigger);
 Input->BindAxis(TEXT("XRRightTrigger"),this,&ASplatXRPawn::SetRightTrigger);
 Input->BindAxis(TEXT("XRLeftGrip"),this,&ASplatXRPawn::SetLeftGrip);
 Input->BindAxis(TEXT("XRRightGrip"),this,&ASplatXRPawn::SetRightGrip);
 Input->BindAxis(TEXT("XRForward"),this,&ASplatXRPawn::Forward);
 Input->BindAxis(TEXT("XRRight"),this,&ASplatXRPawn::Right);
 Input->BindAxis(TEXT("XRTurn"),this,&ASplatXRPawn::Turn);
 Input->BindAxis(TEXT("XRVertical"),this,&ASplatXRPawn::Vertical);
}
void ASplatXRPawn::Tick(float Dt) {
 Super::Tick(Dt);
 if (!IsLocallyControlled()) return;
 if (bWaitForNeutral) {
  TriggerNavigation.Reset(); ActiveTrigger=0;
  Interaction.Reset();
  const bool bNeutral=FMath::Abs(LeftGrip)<.35f && FMath::Abs(RightGrip)<.35f &&
   LeftTrigger<.35f && RightTrigger<.35f &&
   FMath::Abs(ForwardAxis)<StickDeadzone && FMath::Abs(RightAxis)<StickDeadzone &&
   FMath::Abs(TurnAxis)<StickDeadzone && FMath::Abs(VerticalAxis)<StickDeadzone;
  if (!bLocomotionBlocked && bNeutral) bWaitForNeutral=false;
  UpdateTrackedHands(); return;
 }
 if (!bLegacyXRControls) {
  UpdateTriggerNavigation(Dt);
  UpdateTrackedHands(); return;
 }
 if (UpdateInteraction(Dt) || bLocomotionBlocked) { bSnapReady=false; UpdateTrackedHands(); return; }
 Dt=FMath::Clamp(Dt,0.0f,0.05f);
 const FRotator Yaw(0,Camera->GetComponentRotation().Yaw,0);
 const auto Dead=[this](float V){return FMath::Abs(V)>StickDeadzone ? V : 0.0f;};
 const FVector2D Stick(Dead(ForwardAxis),Dead(RightAxis));
 const FVector Delta=Yaw.RotateVector(FVector(Stick.X,Stick.Y,0))*MoveSpeedCm*Dt+FVector(0,0,Dead(VerticalAxis)*VerticalSpeedCm*Dt);
 AddActorWorldOffset(Delta);
 // Rotate around the tracked head, not the room origin.
 const FVector Pivot=Camera->GetComponentLocation();
 float Angle=0;
 if (bSnapTurn) {
  if (FMath::Abs(TurnAxis)>0.7f && bSnapReady) { Angle=FMath::Sign(TurnAxis)*SnapAngle; bSnapReady=false; }
  else if (FMath::Abs(TurnAxis)<0.3f) bSnapReady=true;
 } else Angle=Dead(TurnAxis)*TurnSpeedDegrees*Dt;
 AddActorWorldRotation(FRotator(0,Angle,0));
 AddActorWorldOffset(Pivot-Camera->GetComponentLocation());
 UpdateTrackedHands();
}

bool ASplatXRPawn::UpdateInteraction(float Dt) {
 auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr;
 FTransform Applied,Out; uint64 Id=0;
 if (!Mode || !Mode->TryGetPlacement(Applied,Id)) { Interaction.Reset(); ActiveRequestId=0; return false; }
 if (Id!=ActiveRequestId) { Interaction.Reset(); ActiveRequestId=Id; MarkHandCaptureDiscontinuity(); }
 Interaction.PrecisionGain=GrabPrecisionGain;
 Interaction.bAdaptiveRotation=bAdaptiveGrabRotation;
 if (Interaction.Update(Dt,bLocomotionBlocked,LeftController->IsTracked(),RightController->IsTracked(),
  LeftGrip,RightGrip,LeftController->GetComponentTransform(),RightController->GetComponentTransform(),Applied,Out)) {
  if (!Mode->ApplyPlacement(Out)) Interaction.Reset();
  else MarkHandCaptureDiscontinuity();
 }
 return Interaction.IsBlockingNavigation();
}

void ASplatXRPawn::UpdateTrackedHands()
{
 UWorld* World=GetWorld();
 if (!World) { LeftHand=FSplatTrackedHand{}; RightHand=FSplatTrackedHand{}; return; }
 const float Scale=World->GetWorldSettings()->WorldToMeters;
 FXRHandTrackingState States[2];
 for (int32 I=0; I<2; ++I)
 {
  const bool bRight=I==1;
  FSplatTrackedHand& Hand=bRight?RightHand:LeftHand;
  FXRHandTrackingState& State=States[I];
  UHeadMountedDisplayFunctionLibrary::GetHandTrackingState(
   this,EXRSpaceType::UnrealWorldSpace,bRight?EControllerHand::Right:EControllerHand::Left,State);
  Hand.Update(State,bRight,Scale);
  if (!bShowHandProxies) continue;
  const FColor Color=bRight?FColor::Cyan:FColor::Green;
  for (const FSplatHandCapsule& C:Hand.Capsules)
  {
   const FVector D=C.B-C.A;
   if (D.IsNearlyZero()) DrawDebugSphere(World,C.A,C.Radius,12,Color,false,0.f,0,.1f);
   else DrawDebugCapsule(World,(C.A+C.B)*.5f,D.Size()*.5f+C.Radius,C.Radius,
                        FQuat::FindBetweenNormals(FVector::UpVector,D.GetSafeNormal()),Color,false,0.f,0,.1f);
  }
 }
 if (HandCapture.IsRecording())
 {
  const FTransform Origin=TrackingOrigin->GetComponentTransform();
  if (bCaptureOriginValid &&
     (FVector::Distance(Origin.GetLocation(),CaptureOrigin.GetLocation())>.08*Scale ||
      Origin.GetRotation().AngularDistance(CaptureOrigin.GetRotation())>FMath::DegreesToRadians(20.0)))
    HandCapture.Discontinuity();
  CaptureOrigin=Origin; bCaptureOriginValid=true;
  if (!HandCapture.Record(States[0],States[1],FPlatformTime::Seconds()-CaptureStartSeconds,Scale))
    StopHandCapture();
 }
}

bool ASplatXRPawn::StartHandCapture()
{
 if (!IsLocallyControlled()) return false;
 if (HandCapture.IsRecording()) return true;
 const FString Dir=FPaths::Combine(FPaths::ProjectSavedDir(),TEXT("HandCaptures"));
 IFileManager::Get().MakeDirectory(*Dir,true);
 const FString Path=FPaths::Combine(Dir,TEXT("xr-hands-")+FGuid::NewGuid().ToString(EGuidFormats::Digits)+TEXT(".jsonl"));
 if (!HandCapture.Start(Path)) return false;
 CaptureStartSeconds=FPlatformTime::Seconds(); bCaptureOriginValid=false;
 UE_LOG(LogTemp,Display,TEXT("Local XR hand capture: %s"),*Path);
 return true;
}

void ASplatXRPawn::StopHandCapture() { HandCapture.Stop(); bCaptureOriginValid=false; }
void ASplatXRPawn::MarkHandCaptureDiscontinuity()
{
 if (HandCapture.IsRecording()) HandCapture.Discontinuity();
 bCaptureOriginValid=false;
}
void ASplatXRPawn::EndPlay(const EEndPlayReason::Type Reason)
{
 StopHandCapture();
 Super::EndPlay(Reason);
}

void ASplatXRPawn::UpdateTriggerNavigation(float Dt) {
 // Grip is reserved for local anatomy, never for a global transform.
 if (bLocomotionBlocked || LeftGrip>=.55f || RightGrip>=.55f) {
  if (ActiveTrigger!=0 || LeftTrigger>=.55f || RightTrigger>=.55f) bWaitForNeutral=true;
  ActiveTrigger=0; TriggerNavigation.Reset(); return;
 }
 if (ActiveTrigger==0) {
  if (RightTrigger>=.55f) ActiveTrigger=2;
  else if (LeftTrigger>=.55f) ActiveTrigger=1;
  else return;
  MarkHandCaptureDiscontinuity();
 }
 const float Value=ActiveTrigger==2?RightTrigger:LeftTrigger;
 auto* Hand=ActiveTrigger==2?RightController.Get():LeftController.Get();
 if (Value<.35f || !Hand || !Hand->IsTracked()) {
  ActiveTrigger=0; TriggerNavigation.Reset(); MarkHandCaptureDiscontinuity();
  if (LeftTrigger>=.35f || RightTrigger>=.35f) bWaitForNeutral=true;
  return;
 }
 const FTransform Rig=GetActorTransform();
 // MotionController is under the rig: evaluate current pose in rig local
 // coordinates, never feed previously moved world coordinates back.
 const FTransform Local=Hand->GetComponentTransform().GetRelativeTransform(Rig);
 FTransform Out;
 const ETriggerMotionResult Result=TriggerNavigation.Update(Rig,Local,Dt,
  TriggerRotationThresholdDegrees,TriggerTranslationCutoffHz,TriggerRotationCutoffHz,Out);
 if (Result==ETriggerMotionResult::Rejected) {
  ActiveTrigger=0; TriggerNavigation.Reset(); bWaitForNeutral=true;
  MarkHandCaptureDiscontinuity();
  return;
 }
 if (Result==ETriggerMotionResult::Applied) {
  if (!SetActorTransform(Out,false,nullptr,ETeleportType::TeleportPhysics)) {
   ActiveTrigger=0; TriggerNavigation.Reset(); bWaitForNeutral=true;
  }
 }
}

bool ASplatXRPawn::FaceAssetCenter(const FVector& Center) {
 if (!IsLocallyControlled() || !CanAutoFace() || !Camera) return false;
 FTransform Out;
 if (!FSplatAutoFace::Compute(GetActorTransform(),Camera->GetComponentLocation(),Camera->GetForwardVector(),Center,Out))
  return true; // degenerate horizontal direction: keep existing heading
 if (!SetActorTransform(Out,false,nullptr,ETeleportType::TeleportPhysics)) return false;
 TriggerNavigation.Reset(); Interaction.Reset(); ActiveTrigger=0;
 MarkHandCaptureDiscontinuity();
 return true;
}
