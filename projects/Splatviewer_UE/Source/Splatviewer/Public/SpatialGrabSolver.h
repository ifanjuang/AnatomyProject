#pragma once
#include "CoreMinimal.h"

// Inputs are filtered world-space rigid hand poses. Output is object placement.
// Rebase on every gesture transition and after tracking recovery.
struct FSpatialGrabSolver {
 enum class EMode : uint8 { Idle, OneHand, TwoHands };
 EMode Mode=EMode::Idle;
 FTransform StartObject=FTransform::Identity, StartHand=FTransform::Identity;
 FVector StartMid=FVector::ZeroVector, StartAxis=FVector::ForwardVector;
 FQuat StartLeft=FQuat::Identity, StartRight=FQuat::Identity;
 double StartDistance=0;
 FVector PreviousAxis=FVector::ForwardVector;
 FQuat Transport=FQuat::Identity;
 double PreviousTwist=0;
 double MinDistanceCm=8, MinScale=0.05, MaxScale=20;
 void Reset() { Mode=EMode::Idle; }
 void BeginOne(const FTransform& Hand,const FTransform& Object) {
  StartHand=Hand; StartObject=Object; Mode=EMode::OneHand;
 }
 bool BeginTwo(const FTransform& L,const FTransform& R,const FTransform& Object) {
  const FVector D=R.GetLocation()-L.GetLocation();
  if (D.Size()<MinDistanceCm) return false;
  StartDistance=D.Size(); StartAxis=D/StartDistance;
  PreviousAxis=StartAxis; Transport=FQuat::Identity; PreviousTwist=0;
  StartMid=(L.GetLocation()+R.GetLocation())*0.5;
  StartLeft=L.GetRotation(); StartRight=R.GetRotation();
  StartObject=Object; Mode=EMode::TwoHands; return true;
 }
 bool SolveOne(const FTransform& Hand,FTransform& Out) const {
  if (Mode!=EMode::OneHand || Hand.ContainsNaN()) return false;
  const FQuat Q=(Hand.GetRotation()*StartHand.GetRotation().Inverse()).GetNormalized();
  Out=FTransform((Q*StartObject.GetRotation()).GetNormalized(),
   Hand.GetLocation()+Q.RotateVector(StartObject.GetLocation()-StartHand.GetLocation()),StartObject.GetScale3D());
  return !Out.ContainsNaN();
 }
 bool SolveTwo(const FTransform& L,const FTransform& R,FTransform& Out) {
  if (Mode!=EMode::TwoHands || L.ContainsNaN() || R.ContainsNaN()) return false;
  const FVector D=R.GetLocation()-L.GetLocation();
  const double Distance=D.Size();
  if (Distance<MinDistanceCm) return false;
  const FVector Axis=D/Distance;
  // Minimal swing; controller orientations supply the remaining axial twist.
  if (FVector::DotProduct(PreviousAxis,Axis)<-0.95) return false;
  const FQuat Swing=(FQuat::FindBetweenNormals(PreviousAxis,Axis)*Transport).GetNormalized();
  auto Twist=[&](const FQuat& Current,const FQuat& Initial) {
   FQuat Residual=(Current*Initial.Inverse()*Swing.Inverse()).GetNormalized();
   const FVector V(Residual.X,Residual.Y,Residual.Z);
   const double S=FVector::DotProduct(V,Axis);
   return FMath::UnwindRadians(2.0*FMath::Atan2(S,Residual.W));
  };
  const double A=Twist(L.GetRotation(),StartLeft), B=Twist(R.GetRotation(),StartRight);
  const double Mean=PreviousTwist+0.5*(FMath::UnwindRadians(A-PreviousTwist)+FMath::UnwindRadians(B-PreviousTwist));
  const FQuat Q=(FQuat(Axis,Mean)*Swing).GetNormalized();
  const double Base=StartObject.GetScale3D().GetMax();
  if (Base<=UE_SMALL_NUMBER) return false;
  const double Ratio=FMath::Clamp(Distance/StartDistance,MinScale/Base,MaxScale/Base);
  const FVector Mid=(L.GetLocation()+R.GetLocation())*0.5;
  Out=FTransform((Q*StartObject.GetRotation()).GetNormalized(),
   Mid+Q.RotateVector((StartObject.GetLocation()-StartMid)*Ratio),StartObject.GetScale3D()*Ratio);
  if (Out.ContainsNaN()) return false;
  PreviousAxis=Axis; Transport=Swing; PreviousTwist=Mean;
  return true;
 }
};
