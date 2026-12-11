#pragma once
#include "CoreMinimal.h"

// Preserve the tracked eye pivot. Never introduce pitch/roll to face a target.
struct FSplatAutoFace {
 static bool Compute(const FTransform& Rig,const FVector& Eye,const FVector& Forward,const FVector& Target,FTransform& Out) {
  if (Rig.ContainsNaN() || Eye.ContainsNaN() || Forward.ContainsNaN() || Target.ContainsNaN()) return false;
  FVector A(Forward.X,Forward.Y,0), B(Target.X-Eye.X,Target.Y-Eye.Y,0);
  if (!A.Normalize() || !B.Normalize()) return false;
  const double Angle=FMath::Atan2(FVector::CrossProduct(A,B).Z,FVector::DotProduct(A,B));
  if (!FMath::IsFinite(Angle)) return false;
  const FQuat Delta(FVector::UpVector,Angle);
  Out=FTransform((Delta*Rig.GetRotation()).GetNormalized(),
   Eye+Delta.RotateVector(Rig.GetLocation()-Eye),Rig.GetScale3D());
  return !Out.ContainsNaN();
 }
};
