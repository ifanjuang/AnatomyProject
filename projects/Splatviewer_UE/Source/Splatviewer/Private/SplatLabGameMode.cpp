#include "SplatLabGameMode.h"
#include "GuwinstonRenderer.h"
#include "SplatPrefetchPolicy.h"
#include "HumanAssetAppearanceActor.h"
#include "SplatXRPawn.h"
#include "SplatLibraryController.h"
#include "GameFramework/DefaultPawn.h"
#include "GameFramework/PlayerController.h"
#include "Engine/World.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"

ASplatLabGameMode::ASplatLabGameMode() {
 PrimaryActorTick.bCanEverTick=true;
 PrimaryActorTick.bStartWithTickEnabled=true;
 // Experimental UMG host; opt in until UE5.9 packaged/Quest qualification.
 if (FParse::Param(FCommandLine::Get(),TEXT("LibraryUI")) ||
     (FParse::Param(FCommandLine::Get(),TEXT("vr")) && !FParse::Param(FCommandLine::Get(),TEXT("desktop")) && !FParse::Param(FCommandLine::Get(),TEXT("LegacyXRControls")))) PlayerControllerClass=ASplatLibraryController::StaticClass();
 DefaultPawnClass=FParse::Param(FCommandLine::Get(),TEXT("vr")) && !FParse::Param(FCommandLine::Get(),TEXT("desktop")) ? ASplatXRPawn::StaticClass() : ADefaultPawn::StaticClass();
}
ASplatLabGameMode::~ASplatLabGameMode() = default;
void ASplatLabGameMode::StartPlay() {
 Super::StartPlay();
 bAutoFace=!FParse::Param(FCommandLine::Get(),TEXT("NoAutoFace")) && !FParse::Param(FCommandLine::Get(),TEXT("LegacyXRControls"));
 bAsyncFolderImport=FParse::Param(FCommandLine::Get(),TEXT("AsyncPly"));
 bPrefetchNeighbors=bAsyncFolderImport && FParse::Param(FCommandLine::Get(),TEXT("PrefetchNeighbors"));
 bGpuPrewarm=bAsyncFolderImport && FParse::Param(FCommandLine::Get(),TEXT("GpuPrewarm"));
 int32 GpuMiB=0;
 if (FParse::Value(FCommandLine::Get(),TEXT("GpuCacheMiB="),GpuMiB)) {
  if (auto* CVar=IConsoleManager::Get().FindConsoleVariable(TEXT("gs.LabStaticCacheMiB"))) {
   CVar->Set(FMath::Clamp(GpuMiB,0,4096),ECVF_SetByCommandline);
  } else {
   bGpuPrewarm=false;
   UE_LOG(LogTemp,Warning,TEXT("GPU cache patch unavailable in this build"));
  }
 }
 if (bGpuPrewarm) {
  auto* CVar=IConsoleManager::Get().FindConsoleVariable(TEXT("gs.LabStaticCacheMiB"));
  if (!CVar || CVar->GetInt()<=0) {
   bGpuPrewarm=false;
   UE_LOG(LogTemp,Warning,TEXT("GPU prewarm requires patched renderer and positive GPU cache budget"));
  }
 }
 double Rate=10.; int32 MiB=512;
 if (FParse::Value(FCommandLine::Get(),TEXT("PlaybackFPS="),Rate) && FMath::IsFinite(Rate) && Rate>=1. && Rate<=240.) DefaultPlaybackRate=Rate;
 PlaybackRate=DefaultPlaybackRate;
 if (FParse::Value(FCommandLine::Get(),TEXT("PlyCacheMiB="),MiB)) CacheBudgetBytes=static_cast<int64>(FMath::Clamp(MiB,0,8192))*1024*1024;

 FString AppearancePath;
 FString SplatPath;
 FString BindingPhysicsPath;
 FString AssetDirectory;
 const bool bHasFolder=FParse::Value(FCommandLine::Get(),TEXT("Asset="),AssetDirectory);
 FParse::Value(FCommandLine::Get(),TEXT("BindingPhysics="),BindingPhysicsPath);
 const bool bHasAppearance=FParse::Value(
  FCommandLine::Get(),TEXT("Appearance="),AppearancePath
 );
 const bool bHasSplat=FParse::Value(
  FCommandLine::Get(),TEXT("Splat="),SplatPath
 );

 if (bHasFolder) {
  if (bHasAppearance || bHasSplat || !BindingPhysicsPath.IsEmpty()) {
   UE_LOG(LogTemp,Error,TEXT("-Asset cannot be combined with -Splat, -Appearance or -BindingPhysics"));
   return;
  }
  FString Error;
  if (!OpenAssetFolder(AssetDirectory,Error))
   UE_LOG(LogTemp,Error,TEXT("Asset folder import failed: %s"),*Error);
  return;
 }

 if (bHasAppearance) {
  if (!BindingPhysicsPath.IsEmpty()) UE_LOG(LogTemp,Warning,TEXT("-BindingPhysics currently supports direct -Splat diagnostics only"));
  if (bHasSplat) {
   UE_LOG(
    LogTemp,
    Warning,
    TEXT("-Appearance takes precedence over -Splat; direct splat argument ignored")
   );
  }

  FActorSpawnParameters SpawnParameters;
  SpawnParameters.Name=TEXT("HumanAssetAppearance");
  SpawnParameters.SpawnCollisionHandlingOverride=
   ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

  AppearanceActor=GetWorld()->SpawnActor<AHumanAssetAppearanceActor>(
   AHumanAssetAppearanceActor::StaticClass(),
   FTransform::Identity,
   SpawnParameters
  );

  if (!AppearanceActor) {
   UE_LOG(LogTemp,Error,TEXT("Could not spawn Human Asset Appearance actor"));
   return;
  }

  const FString AbsolutePath=FPaths::ConvertRelativePathToFull(AppearancePath);
  if (!AppearanceActor->LoadAppearanceAsset(AbsolutePath)) {
   UE_LOG(
    LogTemp,
    Error,
    TEXT("Appearance load failed: %s"),
    *AppearanceActor->GetLastError()
   );
   AppearanceActor->Destroy();
   AppearanceActor=nullptr;
   return;
  }

  Placement=AppearanceActor->GetActorTransform();
  bPlacementAvailable=true;

  UE_LOG(
   LogTemp,
   Display,
   TEXT("Human Asset Appearance accepted: engine=%s path=%s"),
   *AppearanceActor->GetGeometryEngine(),
   *AbsolutePath
  );
  return;
 }

 if (bHasSplat) {
  Renderer=MakeUnique<FGuwinstonRenderer>(GetWorld());

  FSplatLoadRequest Request;
  Request.AbsolutePath=FPaths::ConvertRelativePathToFull(SplatPath);
  if (!BindingPhysicsPath.IsEmpty()) Request.BindingPhysicsPath=FPaths::ConvertRelativePathToFull(BindingPhysicsPath);
  if (!Renderer->BeginLoad(Request)) {
   UE_LOG(LogTemp,Error,TEXT("Splat lab load failed: %s"),*Renderer->GetStatus().Error);
  } else {
   DirectSplatPath=Request.AbsolutePath;
   Placement=Request.Placement; bPlacementAvailable=true; bPendingAutoFace=bAutoFace;
   UE_LOG(LogTemp,Display,TEXT("Splat lab import accepted; GPU readiness not verified"));
  }
 }
}
void ASplatLabGameMode::EndPlay(const EEndPlayReason::Type Reason) {
 StopPlayback();
 bPendingAutoFace=false;
 bPlacementAvailable=false;
 PendingFrameIndex=INDEX_NONE; PendingFolder=FSplatFolderAsset{};
 DeferredFrameIndex=INDEX_NONE; DeferredFolder=FSplatFolderAsset{}; NeighborQueue.Reset();
 bSpeculativePending=false; SpeculativePath.Reset();
 CurrentFrameIndex=INDEX_NONE;
 DirectSplatPath.Reset();
 CurrentFolderAsset=FSplatFolderAsset{};

 if (AppearanceActor) {
  AppearanceActor->UnloadAppearance();
  AppearanceActor->Destroy();
  AppearanceActor=nullptr;
 }

 if (Renderer) {
  Renderer->Shutdown();
  Renderer.Reset();
 }

 Super::EndPlay(Reason);
}

bool ASplatLabGameMode::TryGetPlacement(FTransform& Out,uint64& RequestId) const {
 if (!bPlacementAvailable) return false;

 if (AppearanceActor) {
  Out=AppearanceActor->GetActorTransform();
  RequestId=static_cast<uint64>(AppearanceActor->GetLoadGeneration());
  return true;
 }

 if (!Renderer) return false;
 Out=Placement;
 RequestId=Renderer->GetStatus().RequestId;
 return true;
}

bool ASplatLabGameMode::ApplyPlacement(const FTransform& Value) {
 if (!bPlacementAvailable || Value.ContainsNaN()) return false;

 if (AppearanceActor) {
  if (!AppearanceActor->SetActorTransform(
   Value,
   false,
   nullptr,
   ETeleportType::TeleportPhysics
  )) {
   return false;
  }
  Placement=Value;
  return true;
 }

 if (!Renderer || !Renderer->SetPlacement(Value)) return false;
 Placement=Value;
 return true;
}

bool ASplatLabGameMode::SubmitFolderFrame(const FSplatFolderAsset& Folder,int32 FrameIndex,const FTransform& NewPlacement,bool bNewAsset,FString& Error) {
 check(IsInGameThread());
 Error.Reset();
 if (IsFolderLoadPending()) { Error=TEXT("Asset preparation busy; cancel or wait for completion"); return false; }
 if (!Folder.Frames.IsValidIndex(FrameIndex)) { Error=TEXT("Frame index out of range"); return false; }
 if (!FPaths::FileExists(Folder.Frames[FrameIndex])) { Error=TEXT("Frame file missing"); return false; }
 if (!Renderer) { Renderer=MakeUnique<FGuwinstonRenderer>(GetWorld()); Renderer->SetPreparedCacheBudget(CacheBudgetBytes); }
 FSplatLoadRequest Request;
 Request.AbsolutePath=Folder.Frames[FrameIndex];
 Request.UniformSourceScale=Folder.SourceScale;
 Request.Placement=NewPlacement;
 // Sidecars are discovery candidates only. Never apply them to an arbitrary frame.
 if (bAsyncFolderImport) {
  // A speculative decode cannot be interrupted inside the pinned quantizer.
  // Queue one foreground request and drain it without changing the active scene.
  if (bSpeculativePending) {
   DeferredFolder=Folder;
   DeferredFrameIndex=FrameIndex;
   DeferredPlacement=NewPlacement;
   bDeferredNewAsset=bNewAsset;
   if (SpeculativePath!=Request.AbsolutePath) Renderer->CancelLoad();
   NeighborQueue.Reset();
   return true;
  }
  if (!Renderer->BeginPrepare(Request,Error)) return false;
  bPendingNewAsset=bNewAsset;
  if (bNewAsset) PendingFolder=Folder;
  PendingFrameIndex=FrameIndex;
  return true;
 }
 if (!Renderer->BeginLoad(Request)) {
  Error=Renderer->GetStatus().Error;
  if (!AppearanceActor) { bPlacementAvailable=false; bPendingAutoFace=false; CurrentFrameIndex=INDEX_NONE; DirectSplatPath.Reset(); }
  return false;
 }
 if (bNewAsset) { CurrentFolderAsset=Folder; PlaybackRate=Folder.FPS>0?Folder.FPS:DefaultPlaybackRate; bPendingAutoFace=bAutoFace; }
 CommitFolderFrame(FrameIndex,NewPlacement);
 if (bNewAsset) RefreshNeighborQueue();
 return true;
}

void ASplatLabGameMode::CommitFolderFrame(int32 FrameIndex,const FTransform& NewPlacement) {
 if (AppearanceActor) {
  AppearanceActor->UnloadAppearance();
  AppearanceActor->Destroy();
  AppearanceActor=nullptr;
 }
 DirectSplatPath.Reset();
 Placement=NewPlacement;
 bPlacementAvailable=true;
 CurrentFrameIndex=FrameIndex;
 if (!bPendingPlayback) UE_LOG(LogTemp,Display,TEXT("Asset frame submitted %d/%d; GPU readiness not verified"),
   FrameIndex+1,CurrentFolderAsset.Frames.Num());
}

void ASplatLabGameMode::Tick(float DeltaSeconds) {
 Super::Tick(DeltaSeconds);
 UpdateAutoFace();
 Playback.Advance(DeltaSeconds);
 if (!Renderer) return;
 if (bSpeculativePending && !DrainNeighborPrefetch()) return;
 if (!IsFolderLoadPending()) {
  if (Playback.bPlaying && Renderer->CanBeginPrepare()) {
   const int32 Next=FSplatSequenceClock::Next(CurrentFrameIndex,CurrentFolderAsset.Frames.Num());
   FString Error;
   if (SubmitFolderFrame(CurrentFolderAsset,Next,Placement,false,Error)) bPendingPlayback=true;
   else { StopPlayback(); UE_LOG(LogTemp,Warning,TEXT("Playback stopped: %s"),*Error); }
  } else if (!Playback.bPlaying) StartNeighborPrefetch();
  return;
 }
 // Optional GPU prewarm must run BEFORE the clock gate, while the old frame is active.
 if (bGpuPrewarm && bPendingPlayback && Playback.bPlaying) Renderer->WarmPendingGpu();
 // Prepare the next frame immediately, but retain the current frame until due.
 if (bPendingPlayback && Playback.bPlaying && !Playback.IsDue()) return;
 FString Error;
 const FTransform NextPlacement=bPendingNewAsset?FTransform::Identity:Placement;
 const EPreparedPoll Result=Renderer->PollPrepared(NextPlacement,Error);
 if (Result==EPreparedPoll::Pending) return;
 if (Result==EPreparedPoll::Submitted) {
  if (bPendingNewAsset) {
   CurrentFolderAsset=MoveTemp(PendingFolder);
   PlaybackRate=CurrentFolderAsset.FPS>0?CurrentFolderAsset.FPS:DefaultPlaybackRate;
   bPendingAutoFace=bAutoFace;
   RefreshNeighborQueue();
  }
  CommitFolderFrame(PendingFrameIndex,NextPlacement);
  if (bPendingPlayback) Playback.Submitted();
  Error=TEXT("Frame submitted (GPU readiness unverified)");
 } else if (Result==EPreparedPoll::Discarded) Error=TEXT("Preparation cancelled; previous asset retained");
 if (bPendingPlayback && Result!=EPreparedPoll::Submitted) Playback.Stop();
 const bool bWasPlayback=bPendingPlayback;
 bPendingPlayback=false;
 PendingFolder=FSplatFolderAsset{};
 PendingFrameIndex=INDEX_NONE;
 bPendingNewAsset=false;
 if (!bWasPlayback || Result!=EPreparedPoll::Submitted) {
  UE_LOG(LogTemp,Display,TEXT("Async folder import: %s"),*Error);
  if (auto* C=Cast<ASplatLibraryController>(GetWorld()->GetFirstPlayerController())) C->ReportFolderLoadResult(Error);
 }
}

bool ASplatLabGameMode::CancelFolderLoad() {
 Playback.Stop();
 if (DeferredFrameIndex!=INDEX_NONE) {
  DeferredFrameIndex=INDEX_NONE; DeferredFolder=FSplatFolderAsset{};
  if (Renderer) Renderer->CancelLoad();
  return true;
 }
 return IsFolderLoadPending() && Renderer && Renderer->CancelLoad();
}

bool ASplatLabGameMode::OpenAssetFolder(const FString& Directory,FString& Error) {
 FSplatFolderAsset Candidate;
 if (!USplatFolderAssetLibrary::InspectAsset(Directory,Candidate,Error)) return false;
 StopPlayback();
 return SubmitFolderFrame(Candidate,0,FTransform::Identity,true,Error);
}

bool ASplatLabGameMode::SelectAssetFrame(int32 FrameIndex,FString& Error) {
 StopPlayback();
 if (IsFolderLoadPending()) { Error=TEXT("Asset preparation busy"); return false; }
 if (FrameIndex==CurrentFrameIndex && bPlacementAvailable) { Error.Reset(); return true; }
 return SubmitFolderFrame(CurrentFolderAsset,FrameIndex,Placement,false,Error);
}

bool ASplatLabGameMode::CycleSiblingAsset(int32 Direction,FString& Error) {
 StopPlayback();
 Error.Reset();
 if (IsFolderLoadPending()) { Error=TEXT("Asset preparation busy"); return false; }
 if (Direction!=1 && Direction!=-1) { Error=TEXT("Invalid direction"); return false; }
 NeighborDirection=Direction;
 if (CurrentFolderAsset.Directory.IsEmpty()) { Error=TEXT("Open an asset folder first"); return false; }
 const FString Parent=FPaths::GetPath(CurrentFolderAsset.Directory);
 TArray<FString> Names;
 IFileManager::Get().FindFiles(Names,*FPaths::Combine(Parent,TEXT("*")),false,true);
 Names.RemoveAll([](const FString& N){return N.StartsWith(TEXT("."));});
 Names.Sort([](const FString& A,const FString& B){return USplatFolderAssetLibrary::NaturalLess(A,B);});
 const FString Current=FPaths::GetCleanFilename(CurrentFolderAsset.Directory);
 const int32 Index=Names.IndexOfByPredicate([&](const FString& N){return N.Equals(Current,ESearchCase::IgnoreCase);});
 if (Index==INDEX_NONE || Names.Num()<2) { Error=TEXT("No neighboring asset"); return false; }
 for (int32 Step=1;Step<Names.Num();++Step) {
  const int32 Next=static_cast<int32>((static_cast<int64>(Index)+Names.Num()+static_cast<int64>(Direction)*Step)%Names.Num());
  FSplatFolderAsset Candidate; FString CandidateError;
  if (!USplatFolderAssetLibrary::InspectAsset(FPaths::Combine(Parent,Names[Next]),Candidate,CandidateError)) continue;
  return SubmitFolderFrame(Candidate,0,FTransform::Identity,true,Error);
 }
 Error=TEXT("No other valid asset folder");
 return false;
}

bool ASplatLabGameMode::TogglePlayback(FString& Error) {
 Error.Reset();
 if (Playback.bPlaying) { StopPlayback(); return true; }
 if (!bAsyncFolderImport || !Renderer || !Renderer->CanPrepareAsync()) {
  Error=TEXT("Playback requires the patched -AsyncPly backend"); return false;
 }
 if (IsFolderLoadPending() || CurrentFrameIndex==INDEX_NONE || !bPlacementAvailable) {
  Error=TEXT("Wait for the current preparation to finish"); return false;
 }
 if (!Playback.Start(PlaybackRate,CurrentFolderAsset.Frames.Num())) {
  Error=TEXT("Select a sequence with at least two frames"); return false;
 }
 NeighborQueue.Reset();
 if (bSpeculativePending) Renderer->CancelLoad();
 UE_LOG(LogTemp,Display,TEXT("Experimental sequence playback target %.2f FPS; actual GPU presentation not measured"),PlaybackRate);
 return true;
}
void ASplatLabGameMode::StopPlayback() {
 Playback.Stop();
 if (bPendingPlayback && Renderer) Renderer->CancelLoad();
}
bool ASplatLabGameMode::SetPlaybackFPS(double FPS) {
 if (!FMath::IsFinite(FPS) || FPS<1. || FPS>240.) return false;
 PlaybackRate=FPS;
 if (Playback.bPlaying) { Playback.FPS=FPS; Playback.Submitted(); }
 return true;
}
int64 ASplatLabGameMode::GetPreparedCacheBytes() const {
 return Renderer?Renderer->GetPreparedCacheBytes():0;
}

void ASplatLabGameMode::UpdateAutoFace() {
 if (!bPendingAutoFace || IsFolderLoadPending() || !Renderer || !bPlacementAvailable) return;
 FVector Center;
 if (!Renderer->GetActiveCenter(Center)) { bPendingAutoFace=false; return; }
 auto* PC=GetWorld()?GetWorld()->GetFirstPlayerController():nullptr;
 if (!PC || !PC->IsLocalController() || !PC->GetPawn()) return;
 if (auto* Library=Cast<ASplatLibraryController>(PC); Library && Library->IsAnyPanelOpen()) return;
 if (auto* XR=Cast<ASplatXRPawn>(PC->GetPawn())) {
  if (XR->FaceAssetCenter(Center)) bPendingAutoFace=false;
  return;
 }
 FVector Eye; FRotator View;
 PC->GetPlayerViewPoint(Eye,View);
 const FVector Direction=Center-Eye;
 if (!Direction.ContainsNaN() && !Direction.IsNearlyZero()) PC->SetControlRotation(Direction.Rotation());
 bPendingAutoFace=false;
}

void ASplatLabGameMode::RefreshNeighborQueue() {
 NeighborQueue.Reset();
 if (!bPrefetchNeighbors || !Renderer || !Renderer->CanPrepareAsync() || CacheBudgetBytes<=0) return;
 const FString Parent=FPaths::GetPath(CurrentFolderAsset.Directory);
 if (Parent.IsEmpty()) return;
 TArray<FString> Names;
 IFileManager::Get().FindFiles(Names,*FPaths::Combine(Parent,TEXT("*")),false,true);
 Names.RemoveAll([](const FString& N){return N.StartsWith(TEXT("."));});
 Names.Sort([](const FString& A,const FString& B){return USplatFolderAssetLibrary::NaturalLess(A,B);});
 const FString Current=FPaths::GetCleanFilename(CurrentFolderAsset.Directory);
 const int32 Index=Names.IndexOfByPredicate([&](const FString& N){return N.Equals(Current,ESearchCase::IgnoreCase);});
 for (int32 I:FSplatPrefetchPolicy::Neighbors(Index,Names.Num(),NeighborDirection,16)) {
  FSplatFolderAsset Asset; FString Error;
  if (!USplatFolderAssetLibrary::InspectAsset(FPaths::Combine(Parent,Names[I]),Asset,Error)) continue;
  if (Asset.Frames.IsEmpty() || Renderer->IsPreparedCached(Asset.Frames[0])) continue;
  FSplatLoadRequest R;
  R.AbsolutePath=Asset.Frames[0]; R.UniformSourceScale=Asset.SourceScale; R.bSpeculative=true;
  NeighborQueue.Add(MoveTemp(R));
  if (NeighborQueue.Num()>=2) break;
 }
}
void ASplatLabGameMode::StartNeighborPrefetch() {
 if (!bPrefetchNeighbors || bSpeculativePending || IsFolderLoadPending() || !Renderer ||
     !Renderer->CanBeginPrepare() || Playback.bPlaying) return;
 while (!NeighborQueue.IsEmpty()) {
  const auto R=NeighborQueue[0]; NeighborQueue.RemoveAt(0);
  if (Renderer->IsPreparedCached(R.AbsolutePath)) continue;
  FString Error;
  if (Renderer->BeginPrepare(R,Error)) {
   bSpeculativePending=true; SpeculativePath=R.AbsolutePath;
   return;
  }
 }
}
bool ASplatLabGameMode::DrainNeighborPrefetch() {
 FString Error;
 const EPreparedPoll Result=Renderer->PollPrepared(FTransform::Identity,Error,true);
 if (Result==EPreparedPoll::Pending) return false;
 bSpeculativePending=false; SpeculativePath.Reset();
 if (DeferredFrameIndex!=INDEX_NONE) {
  FSplatFolderAsset Folder=MoveTemp(DeferredFolder);
  const int32 Frame=DeferredFrameIndex;
  DeferredFrameIndex=INDEX_NONE;
  DeferredFolder=FSplatFolderAsset{};
  if (!SubmitFolderFrame(Folder,Frame,DeferredPlacement,bDeferredNewAsset,Error)) {
   UE_LOG(LogTemp,Warning,TEXT("Deferred foreground request failed: %s"),*Error);
   if (auto* C=Cast<ASplatLibraryController>(GetWorld()->GetFirstPlayerController())) C->ReportFolderLoadResult(Error);
  }
  return false; // poll any newly started foreground job on the next tick
 }
 return true;
}

FSplatActiveAssetInfo ASplatLabGameMode::GetActiveAssetInfo() const {
 check(IsInGameThread());
 FSplatActiveAssetInfo Info;
 if (AppearanceActor) Info=AppearanceActor->GetActiveAssetInfo();
 else if (Renderer) {
  const auto Status=Renderer->GetStatus();
  Info.State=Status.State; Info.Error=Status.Error;
  Info.Backend=Renderer->GetBackendName().ToString();
  Info.CacheBytes=Renderer->GetPreparedCacheBytes();
  if (bPlacementAvailable && (Status.State==ESplatLoadState::Submitted || Status.State==ESplatLoadState::Ready)) {
   Info.SplatCount=Status.SplatCount; Info.GpuBytes=Status.GpuResidentBytes; Info.CpuBytes=Status.CpuResidentBytes;
   Info.DisplayScale=Placement.GetScale3D();
   if (CurrentFolderAsset.Frames.IsValidIndex(CurrentFrameIndex)) {
    Info.Representation=CurrentFolderAsset.Frames.Num()>1?ESplatActiveRepresentation::PlySequence:ESplatActiveRepresentation::StaticPly;
    Info.Path=CurrentFolderAsset.Frames[CurrentFrameIndex];
    Info.FrameIndex=CurrentFrameIndex; Info.FrameCount=CurrentFolderAsset.Frames.Num();
    Info.SourceScale=CurrentFolderAsset.SourceScale;
    Info.bAppearanceCandidate=!CurrentFolderAsset.AppearanceCandidate.IsEmpty();
    Info.bPhysicsCandidate=!CurrentFolderAsset.PhysicsCandidate.IsEmpty();
    Info.FPS=PlaybackRate; Info.bPlaying=Playback.bPlaying;
    Info.bCanPlayback=Info.IsSequence() && bAsyncFolderImport && Renderer->CanPrepareAsync();
   } else if (!DirectSplatPath.IsEmpty()) {
    Info.Representation=ESplatActiveRepresentation::StaticPly;
    Info.Path=DirectSplatPath; Info.FrameIndex=0; Info.FrameCount=1;
   }
  }
 }
 Info.bPending=IsFolderLoadPending();
 if (DeferredFrameIndex!=INDEX_NONE && DeferredFolder.Frames.IsValidIndex(DeferredFrameIndex))
  Info.PendingPath=DeferredFolder.Frames[DeferredFrameIndex];
 else if (PendingFrameIndex!=INDEX_NONE) {
  const auto& Folder=bPendingNewAsset?PendingFolder:CurrentFolderAsset;
  if (Folder.Frames.IsValidIndex(PendingFrameIndex)) Info.PendingPath=Folder.Frames[PendingFrameIndex];
 }
 Info.bCanTransform=bPlacementAvailable && Info.Representation!=ESplatActiveRepresentation::None &&
  (Info.State==ESplatLoadState::Ready || Info.State==ESplatLoadState::Submitted) && !Info.bPending;
 return Info;
}

bool ASplatLabGameMode::AdjustActiveScale(double Factor) {
 if (!FMath::IsFinite(Factor) || Factor<=0. || !GetActiveAssetInfo().bCanTransform) return false;
 FTransform T; uint64 Id=0;
 if (!TryGetPlacement(T,Id)) return false;
 const FVector S=T.GetScale3D()*Factor;
 if (S.ContainsNaN() || S.GetMin()<.01 || S.GetMax()>100.) return false;
 T.SetScale3D(S);
 return ApplyPlacement(T);
}
