#pragma once
#include "ISplatRenderer.h"

// All calls on the game thread. A cache-only operation never publishes or
// destroys an actor. A backend may decline optional preparation.
enum class EPreparedPoll : uint8 { Pending, Discarded, Failed, Submitted, Cached };
class ISplatStreamingRenderer : public ISplatRenderer {
public:
 virtual bool CanPrepareAsync() const=0;
 virtual bool CanBeginPrepare() const=0;
 virtual int64 GetPreparedCacheBytes() const=0;
 virtual void SetPreparedCacheBudget(int64 Bytes)=0;
 virtual bool BeginPrepare(const FSplatLoadRequest& Request,FString& Error)=0;
 virtual void WarmPendingGpu()=0;
 virtual EPreparedPoll PollPrepared(const FTransform& Placement,FString& Error,bool bCacheOnly=false)=0;
 virtual bool IsPreparedCached(const FString& AbsolutePath)=0;
 virtual bool GetActiveCenter(FVector& Center) const=0;
};
