#pragma once
#include "CoreMinimal.h"

// Direction-biased, bounded, duplicate-free window. Index order is provided
// by the caller's natural folder ordering; no filesystem or renderer here.
struct FSplatPrefetchPolicy {
 static TArray<int32> Neighbors(int32 Current,int32 Count,int32 Direction,int32 MaxCandidates) {
  TArray<int32> Out;
  if (Count<2 || Current<0 || Current>=Count || MaxCandidates<=0) return Out;
  const int32 Limit=FMath::Min3(MaxCandidates,Count-1,16);
  const int64 Sign=Direction<0?-1:1;
  for (int32 Distance=1;Distance<=Limit && Out.Num()<Limit;++Distance) {
   for (int64 Side : {Sign,-Sign}) {
    const int32 I=int32((int64(Current)+Count+Side*Distance)%Count);
    if (I!=Current) Out.AddUnique(I);
    if (Out.Num()==Limit) break;
   }
  }
  return Out;
 }
};
