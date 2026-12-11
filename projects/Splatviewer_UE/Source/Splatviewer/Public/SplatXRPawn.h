#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "SpatialInteraction.h"
#include "TriggerNavigation.h"
#include "SplatTrackedHand.h"
#include "SplatHandCapture.h"
#include "SplatXRPawn.generated.h"
class USceneComponent;
class UCameraComponent;
class UMotionControllerComponent;
UCLASS()
class SPLATVIEWER_API ASplatXRPawn : public APawn {
 GENERATED_BODY()
public:
 ASplatXRPawn();
 virtual void BeginPlay() override;
 virtual void EndPlay(const EEndPlayReason::Type Reason) override;
 UFUNCTION(BlueprintCallable, Category="Hands") bool StartHandCapture();
 UFUNCTION(BlueprintCallable, Category="Hands") void StopHandCapture();
 UFUNCTION(BlueprintCallable, Category="Hands") void MarkHandCaptureDiscontinuity();
 virtual void Tick(float DeltaSeconds) override;
 virtual void SetupPlayerInputComponent(UInputComponent* Input) override;
 UPROPERTY(EditAnywhere, Category="Locomotion") float MoveSpeedCm=250.0f;
 UPROPERTY(EditAnywhere, Category="Locomotion") float TurnSpeedDegrees=90.0f;
 UPROPERTY(EditAnywhere, Category="Locomotion") float SnapAngle=45.0f;
 UPROPERTY(EditAnywhere, Category="Locomotion") bool bSnapTurn=true;
 UPROPERTY(EditAnywhere, Category="Locomotion") float StickDeadzone=0.2f;
 void SetLocomotionBlocked(bool bBlocked) { bLocomotionBlocked=bBlocked; bWaitForNeutral=true; Interaction.Reset(); TriggerNavigation.Reset(); ActiveTrigger=0; }
 UPROPERTY(EditAnywhere, Category="Locomotion") float VerticalSpeedCm=150.0f;
 UPROPERTY(EditAnywhere, Category="Manipulation", meta=(ClampMin="0.05",ClampMax="1.0")) float GrabPrecisionGain=1.0f;
 UPROPERTY(EditAnywhere, Category="Manipulation") bool bAdaptiveGrabRotation=true;
 UPROPERTY(EditAnywhere, Category="Hands") bool bShowHandProxies=true;
 const FSplatTrackedHand& GetTrackedHand(bool bRight) const { return bRight?RightHand:LeftHand; }
 UPROPERTY(EditAnywhere, Category="Navigation", meta=(ClampMin="0.5",ClampMax="90")) float TriggerRotationThresholdDegrees=2.f;
 // Lower cutoff = stronger damping. Adaptive velocity term keeps large gestures responsive.
 UPROPERTY(EditAnywhere, Category="Navigation", meta=(ClampMin="0.5",ClampMax="30")) float TriggerTranslationCutoffHz=6.f;
 UPROPERTY(EditAnywhere, Category="Navigation", meta=(ClampMin="0.5",ClampMax="30")) float TriggerRotationCutoffHz=4.f;
 bool CanAutoFace() const {
  return CanUseSceneShortcuts() && FMath::Abs(ForwardAxis)<StickDeadzone &&
   FMath::Abs(RightAxis)<StickDeadzone && FMath::Abs(TurnAxis)<StickDeadzone &&
   FMath::Abs(VerticalAxis)<StickDeadzone;
 }
 bool FaceAssetCenter(const FVector& Center);
 bool CanUseSceneShortcuts() const {
  return !bLegacyXRControls && !bLocomotionBlocked && !bWaitForNeutral && ActiveTrigger==0 &&
   LeftTrigger<.35f && RightTrigger<.35f && LeftGrip<.35f && RightGrip<.35f;
 }
 UFUNCTION(BlueprintPure, Category="Hands") bool IsAnatomyGripActive(bool bRight) const {
  return !bLegacyXRControls && !bLocomotionBlocked && !bWaitForNeutral && ActiveTrigger==0 &&
   LeftTrigger<.35f && RightTrigger<.35f && (bRight?RightGrip:LeftGrip)>=.55f;
 }
private:
 FSmoothedTriggerNavigation TriggerNavigation;
 int32 ActiveTrigger=0; // 1 left, 2 right
 bool bLegacyXRControls=false;
 float LeftTrigger=0,RightTrigger=0;
 void SetLeftTrigger(float V) { LeftTrigger=V; }
 void SetRightTrigger(float V) { RightTrigger=V; }
 void UpdateTriggerNavigation(float Dt);
 FSplatTrackedHand LeftHand, RightHand;
 FSplatHandCapture HandCapture;
 bool bCaptureOriginValid=false;
 FTransform CaptureOrigin;
 double CaptureStartSeconds=0;
 void UpdateTrackedHands();
 FSpatialInteraction Interaction;
 uint64 ActiveRequestId=0;
 float LeftGrip=0, RightGrip=0;
 void SetLeftGrip(float V) { LeftGrip=V; }
 void SetRightGrip(float V) { RightGrip=V; }
 bool UpdateInteraction(float Dt);
 bool bSnapReady=true;
 bool bLocomotionBlocked=false;
 bool bWaitForNeutral=false;
 float ForwardAxis=0, RightAxis=0, TurnAxis=0, VerticalAxis=0;
 void Forward(float V) { ForwardAxis=V; }
 void Right(float V) { RightAxis=V; }
 void Turn(float V) { TurnAxis=V; }
 void Vertical(float V) { VerticalAxis=V; }
 UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> TrackingOrigin;
 UPROPERTY(VisibleAnywhere) TObjectPtr<UCameraComponent> Camera;
 UPROPERTY(VisibleAnywhere) TObjectPtr<UMotionControllerComponent> LeftController;
 UPROPERTY(VisibleAnywhere) TObjectPtr<UMotionControllerComponent> RightController;
};
