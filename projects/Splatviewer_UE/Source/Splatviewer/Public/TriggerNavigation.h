#pragma once
#include "CoreMinimal.h"
#include "AdaptivePoseFilter.h"

// Pull the virtual world via the tracked controller by moving the XR rig,
// not the Gaussian asset. Hand poses must be in rig-local tracking space.
struct FTriggerNavigation {
 bool bActive=false, bRotation=false;
 FVector Pivot=FVector::ZeroVector;
 FQuat StartHand=FQuat::Identity, RotationHand=FQuat::Identity, RigRotation=FQuat::Identity;
 void Reset() { bActive=false; bRotation=false; }
 bool Update(const FTransform& Rig,const FTransform& Hand,double ThresholdDeg,FTransform& Out) {
  if (Rig.ContainsNaN() || Hand.ContainsNaN() || !Rig.GetRotation().IsNormalized() ||
      !Hand.GetRotation().IsNormalized() || !Rig.GetScale3D().Equals(FVector::OneVector,1.e-5) ||
      !FMath::IsFinite(ThresholdDeg) || ThresholdDeg<.5 || ThresholdDeg>90) { Reset(); return false; }
  if (!bActive) {
   bActive=true; bRotation=false; StartHand=Hand.GetRotation();
   RigRotation=Rig.GetRotation(); Pivot=Rig.TransformPosition(Hand.GetLocation());
   return false;
  }
  if (!bRotation && FMath::RadiansToDegrees(StartHand.AngularDistance(Hand.GetRotation()))>=ThresholdDeg) {
   // Rebase at entry: no snap when crossing the angular limit.
   bRotation=true; RotationHand=Hand.GetRotation(); RigRotation=Rig.GetRotation();
  }
  const FQuat Q=bRotation?(RigRotation*RotationHand*Hand.GetRotation().Inverse()).GetNormalized():RigRotation;
  Out=FTransform(Q,Pivot-Q.RotateVector(Hand.GetLocation()),FVector::OneVector);
  if (Out.ContainsNaN()) { Reset(); return false; }
  return true;
 }
};

// Filter controller pose in tracking space before solving the inverse rig
// transform. No independent translation/rotation of the rig after the solve:
// the filtered controller remains its common pivot.
enum class ETriggerMotionResult : uint8 { Captured, Applied, Rejected };
struct FSmoothedTriggerNavigation {
 FAdaptivePoseFilter Filter;
 FTriggerNavigation Solver;
 void Reset() { Filter.Reset(); Solver.Reset(); }
 ETriggerMotionResult Update(const FTransform& Rig,const FTransform& RawHand,
  double Dt,double ThresholdDeg,double TranslationHz,double RotationHz,FTransform& Out) {
  auto Reject=[this]() { Reset(); return ETriggerMotionResult::Rejected; };
  if (!FMath::IsFinite(Dt) || Dt<=0 || Dt>.15 ||
      !FMath::IsFinite(TranslationHz) || TranslationHz<.5 || TranslationHz>30 ||
      !FMath::IsFinite(RotationHz) || RotationHz<.5 || RotationHz>30 ||
      RawHand.ContainsNaN() || !RawHand.GetRotation().IsNormalized()) return Reject();
  Filter.MinCutoffHz=TranslationHz;
  Filter.RotationMinCutoffHz=RotationHz;
  Filter.bExponentialResponse=true;
  FTransform Hand;
  if (!Filter.Update(RawHand,Dt,Hand)) return Reject();
  if (Solver.Update(Rig,Hand,ThresholdDeg,Out)) return ETriggerMotionResult::Applied;
  if (Solver.bActive) return ETriggerMotionResult::Captured;
  return Reject();
 }
};
