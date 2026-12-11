#pragma once
#include "ISplatStreamingRenderer.h"
#include "RenderCommandFence.h"
#include "GaussianSurfaceBindings.h"
class UWorld;
class AActor;
class UGaussianSplatAsset;
struct FGuwinstonAsyncState;
// Qualification adapter; synchronous upstream import, no cancellation.
class FGuwinstonRenderer final : public ISplatStreamingRenderer {
public:
 explicit FGuwinstonRenderer(UWorld* InWorld);
 ~FGuwinstonRenderer() override;
 FName GetBackendName() const override;
 FSplatRendererCapabilities GetCapabilities() const override;
 bool SupportsFile(const FString& AbsolutePath) const override;
 bool BeginLoad(const FSplatLoadRequest& Request) override;
 bool CancelLoad() override;
 bool CanPrepareAsync() const override;
 bool CanBeginPrepare() const override;
 int64 GetPreparedCacheBytes() const override;
 void SetPreparedCacheBudget(int64 Bytes) override;
 bool BeginPrepare(const FSplatLoadRequest& Request,FString& Error) override;
 void WarmPendingGpu() override;
 EPreparedPoll PollPrepared(const FTransform& Placement,FString& Error,bool bCacheOnly=false) override;
 bool IsPreparedCached(const FString& AbsolutePath) override;
 bool SetPlacement(const FTransform& Placement) override;
 bool GetActiveCenter(FVector& Center) const override;
 void Unload() override;
 FSplatRendererStatus GetStatus() const override;
 void Shutdown() override;
private:
 void ReleaseActive();
 TWeakObjectPtr<UWorld> World;
 TWeakObjectPtr<AActor> Actor;
 TUniquePtr<FGuwinstonAsyncState> AsyncState;
 // Only the new transient render-only asset is eligible for early CPU release.
 TWeakObjectPtr<UObject> RenderOnlyAsset;
 FSplatRendererStatus Status;
 double UnitScale = 1.0;
 FBox LocalBounds=FBox(ForceInit);
 FRenderCommandFence ReleaseFence;
 FRenderCommandFence SubmissionFence;
 FRenderCommandFence WarmFence;
 TArray<int32> DiagnosticPackedOwners;
 FGaussianBindingSimilarity DiagnosticSimilarity;
};