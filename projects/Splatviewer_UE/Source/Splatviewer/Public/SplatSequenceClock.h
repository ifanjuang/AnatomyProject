#pragma once
#include "CoreMinimal.h"

// Presentation pacing for the experimental CPU-prepared path. No assumption
// that a submitted frame was actually presented by the GPU. No catch-up bursts.
struct FSplatSequenceClock {
 bool bPlaying=false;
 double FPS=10.;
 double Elapsed=0.;
 bool Start(double Rate,int32 Count) {
  if (Count<2 || !FMath::IsFinite(Rate) || Rate<1. || Rate>240.) return false;
  FPS=Rate; Elapsed=0.; bPlaying=true; return true;
 }
 void Stop() { bPlaying=false; Elapsed=0.; }
 void Advance(double Dt) {
  if (bPlaying && FMath::IsFinite(Dt) && Dt>0.)
   Elapsed=FMath::Min(Elapsed+Dt,1./FPS);
 }
 bool IsDue() const { return bPlaying && Elapsed>=1./FPS; }
 void Submitted() { Elapsed=0.; }
 static int32 Next(int32 Current,int32 Count) {
  return Count>1 && Current>=0 && Current<Count ? (Current+1)%Count : INDEX_NONE;
 }
};
