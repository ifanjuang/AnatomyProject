#pragma once
#include "CoreMinimal.h"

// Position in centimeters, angular velocity in radians/second.
// BetaPosition uses meters/second to remain portable across engines.
struct FAdaptivePoseFilter {
 double MinCutoffHz=1.5, DerivativeCutoffHz=1.0;
 double BetaPosition=3.0, BetaRotation=1.0;
 // Optional independent rotation cutoff; zero preserves the legacy filter.
 double RotationMinCutoffHz=0.0;
 bool bExponentialResponse=false;
 // Conservative discontinuity guards, not measured hardware limits.
 double MaxLinearSpeedCm=1500, MaxAngularSpeedRad=35;
 double RotationStability=1.0;
 bool bInitialized=false;
 FVector PreviousRawPosition=FVector::ZeroVector, Position=FVector::ZeroVector, Velocity=FVector::ZeroVector;
 FQuat PreviousRawRotation=FQuat::Identity, Rotation=FQuat::Identity;
 double AngularSpeed=0;
 static double Alpha(double Hz,double Dt) {
  const double X=2.0*PI*FMath::Max(0.01,Hz)*Dt;
  return X/(1.0+X);
 }
 double ResponseAlpha(double Hz,double Dt) const {
  return bExponentialResponse ? 1.0-FMath::Exp(-2.0*PI*FMath::Max(0.01,Hz)*Dt) : Alpha(Hz,Dt);
 }
 void Reset() { bInitialized=false; Velocity=FVector::ZeroVector; AngularSpeed=0; }
 bool Update(const FTransform& Raw,double Dt,FTransform& Out) {
  if (Raw.ContainsNaN() || !FMath::IsFinite(Dt) || Dt<=0 || Raw.GetRotation().SizeSquared()<UE_SMALL_NUMBER) return false;
  const FVector P=Raw.GetLocation();
  FQuat Q=Raw.GetRotation().GetNormalized();
  if (!bInitialized || Dt>0.15) {
   PreviousRawPosition=Position=P; PreviousRawRotation=Rotation=Q;
   Velocity=FVector::ZeroVector; AngularSpeed=0; bInitialized=true;
  } else {
   const double RawAngle=2.0*FMath::Acos(FMath::Clamp(FMath::Abs(PreviousRawRotation|Q),0.0,1.0));
   if ((P-PreviousRawPosition).Size()>MaxLinearSpeedCm*Dt+2.0 || RawAngle>MaxAngularSpeedRad*Dt+0.05) { Reset(); return false; }
   const double A=ResponseAlpha(DerivativeCutoffHz,Dt);
   Velocity=FMath::Lerp(Velocity,(P-PreviousRawPosition)/Dt,A);
   const double Dot=FMath::Clamp(FMath::Abs(PreviousRawRotation|Q),0.0,1.0);
   AngularSpeed=FMath::Lerp(AngularSpeed,2.0*FMath::Acos(Dot)/Dt,A);
   Position=FMath::Lerp(Position,P,ResponseAlpha(MinCutoffHz+BetaPosition*Velocity.Size()/100.0,Dt));
   Rotation=FQuat::Slerp(Rotation,Q,ResponseAlpha((RotationMinCutoffHz>0.0?RotationMinCutoffHz:MinCutoffHz)/FMath::Clamp(RotationStability,1.0,4.0)+BetaRotation*AngularSpeed,Dt)).GetNormalized();
   PreviousRawPosition=P; PreviousRawRotation=Q;
  }
  Out=FTransform(Rotation,Position,FVector::OneVector);
  return true;
 }
};
