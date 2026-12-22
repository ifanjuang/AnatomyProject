#pragma once
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "SplatFolderAsset.h"
#include "SplatSequenceClock.h"
#include "ISplatStreamingRenderer.h"
#include "SplatActiveAssetInfo.h"
#include "SplatLabGameMode.generated.h"

class ISplatStreamingRenderer;
class AHumanAssetAppearanceActor;
UCLASS()
class SPLATVIEWER_API ASplatLabGameMode : public AGameModeBase {
 GENERATED_BODY()
public:
 ASplatLabGameMode();
 virtual ~ASplatLabGameMode() override;
 virtual void StartPlay() override;
 virtual void Tick(float DeltaSeconds) override;
 virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
 bool TryGetPlacement(FTransform& Out,uint64& RequestId) const;
 bool ApplyPlacement(const FTransform& Value);
 UFUNCTION(BlueprintCallable, Category="Splatviewer|Library")
 bool OpenAssetFolder(const FString& Directory,FString& Error);
 UFUNCTION(BlueprintCallable, Category="Splatviewer|Library")
 bool SelectAssetFrame(int32 FrameIndex,FString& Error);
 bool CycleSiblingAsset(int32 Direction,FString& Error);
 UFUNCTION(BlueprintCallable, Category="Splatviewer|Playback") bool TogglePlayback(FString& Error);
 UFUNCTION(BlueprintCallable, Category="Splatviewer|Playback") void StopPlayback();
 UFUNCTION(BlueprintCallable, Category="Splatviewer|Playback") bool SetPlaybackFPS(double FPS);
 UFUNCTION(BlueprintPure, Category="Splatviewer|Playback") bool IsPlaying() const { return Playback.bPlaying; }
 UFUNCTION(BlueprintPure, Category="Splatviewer|Playback") double GetPlaybackFPS() const { return PlaybackRate; }
 int64 GetPreparedCacheBytes() const;
 FSplatActiveAssetInfo GetActiveAssetInfo() const;
 bool AdjustActiveScale(double Factor);
 bool IsFolderLoadPending() const { return PendingFrameIndex!=INDEX_NONE || DeferredFrameIndex!=INDEX_NONE; }
 UFUNCTION(BlueprintCallable, Category="Splatviewer|Library") bool CancelFolderLoad();
 UFUNCTION(BlueprintPure, Category="Splatviewer|Library")
 FSplatFolderAsset GetCurrentFolderAsset() const { return CurrentFolderAsset; }
 const FSplatFolderAsset& GetCurrentFolderAssetRef() const { return CurrentFolderAsset; }
 UFUNCTION(BlueprintPure, Category="Splatviewer|Library")
 int32 GetCurrentFrameIndex() const { return CurrentFrameIndex; }
private:
 bool SubmitFolderFrame(const FSplatFolderAsset& Folder,int32 FrameIndex,const FTransform& NewPlacement,bool bNewAsset,FString& Error);
 void CommitFolderFrame(int32 FrameIndex,const FTransform& NewPlacement);
 void UpdateAutoFace();
 void RefreshNeighborQueue();
 void StartNeighborPrefetch();
 bool DrainNeighborPrefetch();
 bool bPrefetchNeighbors=false;
 bool bSpeculativePending=false;
 FString SpeculativePath;
 TArray<FSplatLoadRequest> NeighborQueue;
 int32 NeighborDirection=1;
 FSplatFolderAsset DeferredFolder;
 FTransform DeferredPlacement=FTransform::Identity;
 int32 DeferredFrameIndex=INDEX_NONE;
 bool bDeferredNewAsset=false;
 bool bAutoFace=true;
 bool bPendingAutoFace=false;
 FSplatSequenceClock Playback;
 double PlaybackRate=10.;
 double DefaultPlaybackRate=10.;
 int64 CacheBudgetBytes=512ll*1024*1024;
 bool bPendingPlayback=false;
 bool bAsyncFolderImport=false;
 bool bGpuPrewarm=false;
 FSplatFolderAsset PendingFolder;
 int32 PendingFrameIndex=INDEX_NONE;
 bool bPendingNewAsset=false;
 FString DirectSplatPath;
 FSplatFolderAsset CurrentFolderAsset;
 int32 CurrentFrameIndex=INDEX_NONE;
 FTransform Placement=FTransform::Identity;
 bool bPlacementAvailable=false;
 TUniquePtr<ISplatStreamingRenderer> Renderer;

 UPROPERTY(Transient)
 TObjectPtr<AHumanAssetAppearanceActor> AppearanceActor=nullptr;
};
