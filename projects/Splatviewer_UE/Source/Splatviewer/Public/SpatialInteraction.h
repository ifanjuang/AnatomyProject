#pragma once
#include "AdaptivePoseFilter.h"
#include "SpatialGrabSolver.h"

// Game-thread state machine. Caller supplies last successfully applied placement.
struct FSpatialInteraction {
 enum class EState : uint8 { Idle, Left, Right, Both, Suspended };
 EState State=EState::Idle;
 FAdaptivePoseFilter LeftFilter, RightFilter;
 FSpatialGrabSolver Solver;
 bool bLeftHeld=false, bRightHeld=false;
 double Press=0.55, Release=0.35;
 double PrecisionGain=1.0;
 double SceneRadiusCm=0; // optional measured radius, zero means unknown
 bool bAdaptiveRotation=true;
 bool IsBlockingNavigation() const { return bLeftHeld || bRightHeld || State!=EState::Idle; }
 void Reset() {
  State=EState::Idle; Solver.Reset(); LeftFilter.Reset(); RightFilter.Reset();
  bLeftHeld=bRightHeld=false;
 }
 bool Update(double Dt, bool bBlocked, bool bLeftTracked, bool bRightTracked,
  double LeftGrip,double RightGrip,const FTransform& LeftRaw,const FTransform& RightRaw,
  const FTransform& Applied,FTransform& Out) {
  auto Held=[this](bool Old,double V){return FMath::IsFinite(V) && V >= (Old?Release:Press);};
  bLeftHeld=Held(bLeftHeld,LeftGrip); bRightHeld=Held(bRightHeld,RightGrip);
  if (!bLeftHeld && !bRightHeld) { Reset(); return false; }
  if (bBlocked || (bLeftHeld&&!bLeftTracked) || (bRightHeld&&!bRightTracked) ||
      !FMath::IsFinite(Dt) || Dt<=0 || Dt>0.15 || Applied.ContainsNaN()) {
   State=EState::Suspended; Solver.Reset(); LeftFilter.Reset(); RightFilter.Reset(); return false;
  }
  const double Lever=FMath::Max(SceneRadiusCm,FMath::Max(bLeftHeld?FVector::Dist(Applied.GetLocation(),LeftRaw.GetLocation()):0.0,bRightHeld?FVector::Dist(Applied.GetLocation(),RightRaw.GetLocation()):0.0));
  LeftFilter.RotationStability=RightFilter.RotationStability=bAdaptiveRotation?FMath::Clamp(Lever/100.0,1.0,4.0):1.0;
  FTransform L,R;
  if ((bLeftHeld&&!LeftFilter.Update(LeftRaw,Dt,L)) ||
      (bRightHeld&&!RightFilter.Update(RightRaw,Dt,R))) {
   State=EState::Suspended; Solver.Reset(); LeftFilter.Reset(); RightFilter.Reset(); return false;
  }
  if (!bLeftHeld) LeftFilter.Reset();
  if (!bRightHeld) RightFilter.Reset();
  const EState Desired=bLeftHeld&&bRightHeld?EState::Both:(bLeftHeld?EState::Left:EState::Right);
  if (Desired!=State) {
   Solver.Reset();
   if (Desired==EState::Both) {
    if (!Solver.BeginTwo(L,R,Applied)) { State=EState::Suspended; return false; }
   } else Solver.BeginOne(Desired==EState::Left?L:R,Applied);
   State=Desired; return false; // no transform change on transition
  }
  const bool bSolved=State==EState::Both?Solver.SolveTwo(L,R,Out):Solver.SolveOne(State==EState::Left?L:R,Out);
  if (!bSolved) { State=EState::Suspended; Solver.Reset(); }
  if (bSolved && PrecisionGain<1.0) {
   const double G=FMath::Clamp(PrecisionGain,0.05,1.0);
   const FTransform Target=Out;
   Out.Blend(Applied,Target,G);
   // Rebase after each precision step so gain reduces motion, not merely delays it.
   if (State==EState::Both) { if (!Solver.BeginTwo(L,R,Out)) State=EState::Suspended; }
   else Solver.BeginOne(State==EState::Left?L:R,Out);
  }
  return bSolved;
 }
};
