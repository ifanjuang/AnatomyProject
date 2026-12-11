#include "GuwinstonRenderer.h"
#include "SplatSourceSha256.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "Misc/Paths.h"
#include "Misc/FileHelper.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformMemory.h"
#include "HAL/PlatformTime.h"
#include "SapiensPhysicsRuntimeAsset.h"
#include "Async/Async.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/EngineVersion.h"
#include "HAL/PlatformProcess.h"
#if SPLATVIEWER_WITH_GUWINSTON
#include "GaussianSplatActor.h"
#include "GaussianSplatAsset.h"
#if PLATFORM_WINDOWS && defined(SPLATVIEWER_GUWINSTON_SOURCE_DIGEST)
#include "GuwinstonPreparedDiskCodec.h"
#define SPLATVIEWER_HAS_DISK_CACHE 1
#endif
#if __has_include("GaussianSplatLabGpuCache.h")
#include "GaussianSplatLabGpuCache.h"
#define SPLATVIEWER_HAS_GPU_WARM 1
#endif
#endif
#ifndef SPLATVIEWER_HAS_DISK_CACHE
#define SPLATVIEWER_HAS_DISK_CACHE 0
#endif
#ifndef SPLATVIEWER_HAS_GPU_WARM
#define SPLATVIEWER_HAS_GPU_WARM 0
#endif

struct FGuwinstonAsyncState {
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 using FPayload=TSharedPtr<FGaussianSplatCompressedData>;
 struct FEntry {
  FString Path;
  int64 Size=-1;
  FDateTime Stamp;
  FPayload Payload;
  int64 Bytes=0;
 };
 TFuture<FPayload> Future;
 FPayload CachedReady;
 TArray<FEntry> Cache; // oldest use first
 int64 CacheBytes=0, Budget=512ll*1024*1024;
 int64 RequestSize=-1;
 FDateTime RequestStamp;
 bool bDecodeFailed=false,bWarmAttempted=false;
#if SPLATVIEWER_HAS_GPU_WARM
 FLabGpuWarmTicket WarmTicket;
 double WarmStartSeconds=0.;
#endif
 bool IsPending() const { return Future.IsValid() || CachedReady.IsValid() || bDecodeFailed; }
 static int64 PayloadBytes(const FGaussianSplatCompressedData& P) {
  return sizeof(P)+P.PackedPositions.GetAllocatedSize()+P.PackedColors.GetAllocatedSize()+
   P.PackedRotations.GetAllocatedSize()+P.PackedScales.GetAllocatedSize()+
   P.PackedNormals.GetAllocatedSize()+P.PackedSHData.GetAllocatedSize()+
   P.ScaleCodebook.GetAllocatedSize()+P.SHCodebook.GetAllocatedSize()+
   P.ChunkPositionMins.GetAllocatedSize()+P.ChunkPositionMaxs.GetAllocatedSize();
 }
 void Remove(int32 I) { CacheBytes-=Cache[I].Bytes; Cache.RemoveAt(I); }
 void Trim(int64 Limit) { while (!Cache.IsEmpty() && CacheBytes>Limit) Remove(0); }
 int64 EffectiveBudget() const {
  const uint64 Free=FPlatformMemory::GetStats().AvailablePhysical;
  // Limit discretionary cache only; worker/proxy/driver allocations separate.
  return FMath::Min(Budget,static_cast<int64>(Free/8));
 }
 FPayload Find(const FString& Path,int64 Size,FDateTime Stamp) {
  for (int32 I=Cache.Num()-1;I>=0;--I) {
   if (Cache[I].Path!=Path) continue;
   if (Cache[I].Size!=Size || Cache[I].Stamp!=Stamp) { Remove(I); continue; }
   FEntry Entry=MoveTemp(Cache[I]); Cache.RemoveAt(I); Cache.Add(MoveTemp(Entry));
   return Cache.Last().Payload;
  }
  return nullptr;
 }
 void Remember(const FString& Path,int64 Size,FDateTime Stamp,const FPayload& Payload,int64 Limit) {
  for (int32 I=Cache.Num()-1;I>=0;--I) if (Cache[I].Path==Path) Remove(I);
  const int64 Bytes=PayloadBytes(*Payload);
  Trim(FMath::Max<int64>(0,Limit-Bytes));
  if (Bytes>Limit || Bytes<=0) return;
  while (Cache.Num()>=64) Remove(0);
  Cache.Add(FEntry{Path,Size,Stamp,Payload,Bytes});
  CacheBytes+=Bytes;
 }
 bool TryRememberSpeculative(const FString& Path,int64 Size,FDateTime Stamp,const FPayload& Payload,int64 Limit) {
  if (Find(Path,Size,Stamp)) return true;
  const int64 Bytes=PayloadBytes(*Payload);
  if (Bytes<=0 || Bytes>Limit-CacheBytes || Cache.Num()>=64) return false;
  Remember(Path,Size,Stamp,Payload,Limit);
  return true;
 }
 void Clear() { Cache.Reset(); CacheBytes=0; CachedReady.Reset(); bDecodeFailed=false; bWarmAttempted=false;
#if SPLATVIEWER_HAS_GPU_WARM
  WarmTicket.Reset();
#endif
 }
 FSplatLoadRequest Request;
 bool bDiscard=false;
#endif
};

FGuwinstonRenderer::FGuwinstonRenderer(UWorld* InWorld): World(InWorld),AsyncState(MakeUnique<FGuwinstonAsyncState>()) {}
FGuwinstonRenderer::~FGuwinstonRenderer() { Shutdown(); }
FName FGuwinstonRenderer::GetBackendName() const { return TEXT("guwinston"); }
FSplatRendererCapabilities FGuwinstonRenderer::GetCapabilities() const {
 FSplatRendererCapabilities C;
#if SPLATVIEWER_WITH_GUWINSTON
 C.Extensions.Add(TEXT("ply"));
#endif
 return C;
}
bool FGuwinstonRenderer::SupportsFile(const FString& Path) const {
 return GetCapabilities().Extensions.Contains(FPaths::GetExtension(Path).ToLower());
}
bool FGuwinstonRenderer::BeginLoad(const FSplatLoadRequest& Request) {
 check(IsInGameThread());
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 if (AsyncState->IsPending()) return false; // never start a second import while a worker owns memory
#endif
 Unload();
 const uint64 Id = Status.RequestId + 1;
 Status = FSplatRendererStatus{};
 Status.RequestId = Id;
 auto Fail = [this](const TCHAR* Error) { Status.State=ESplatLoadState::Failed; Status.Error=Error; return false; };
#if SPLATVIEWER_WITH_GUWINSTON
 if (!World.IsValid() || !SupportsFile(Request.AbsolutePath) || FPaths::IsRelative(Request.AbsolutePath) || !FPaths::FileExists(Request.AbsolutePath))
  return Fail(TEXT("Invalid world or PLY path"));
 if (!FMath::IsFinite(Request.UniformSourceScale) || Request.UniformSourceScale <= 0.0 || Request.Placement.ContainsNaN())
  return Fail(TEXT("Invalid placement or scale"));
 Status.State=ESplatLoadState::Loading;
 Status.Phase=ESplatLoadPhase::Reading;
 auto* A=World->SpawnActor<AGaussianSplatActor>();
 if (!A) return Fail(TEXT("Actor creation failed"));
 Actor=A;
 auto* Asset=NewObject<UGaussianSplatAsset>(A, NAME_None, RF_Transient);
#if defined(SPLATVIEWER_GUWINSTON_BINDING_MAPPING)
 FString VerifiedSha;
 int64 VerifiedSize=-1;
 FDateTime VerifiedTime;
 if (!Request.BindingPhysicsPath.IsEmpty()) {
  // SHA-256 must match the physics manifest. The generic Unreal platform
  // fallback can assert on Win64; use the OS provider and bounded streaming.
  const int64 Size=IFileManager::Get().FileSize(*Request.AbsolutePath);
  const FDateTime Time=IFileManager::Get().GetTimeStamp(*Request.AbsolutePath);
  if (SplatSourceSha256(Request.AbsolutePath,Size,VerifiedSha)) {
   VerifiedSize=Size; VerifiedTime=Time;
   Asset->EnableLabSourceMapping(true);
  } else {
   UE_LOG(LogTemp,Warning,TEXT("Binding diagnostics unavailable: source SHA256 could not be verified; retaining static rendering"));
  }
 }
#else
 if (!Request.BindingPhysicsPath.IsEmpty())
  UE_LOG(LogTemp,Warning,TEXT("Binding diagnostics require the pinned Guwinston source mapping patch; retaining static rendering"));
#endif
 if (!Asset->LoadFromPly(Request.AbsolutePath) || !Asset->IsLoaded()) {
  Unload(); return Fail(TEXT("PLY import failed"));
 }
 UnitScale=Request.UniformSourceScale;
 SetPlacement(Request.Placement);
 A->SetGaussianSplatAsset(Asset);
 SubmissionFence.BeginFence(); // render-command ordering only, not GPU completion
 LocalBounds=Asset->GetBounds();
 Status.SplatCount=Asset->SplatCount;
#if defined(SPLATVIEWER_GUWINSTON_BINDING_MAPPING)
 if (!VerifiedSha.IsEmpty()) {
  const TArray<int32> PackedToSource=Asset->TakeLabPackedToSource();
  FSapiensPhysicsRuntimeAsset Physics;
  FGaussianSurfaceBindings Bindings;
  FString Error;
  if (IFileManager::Get().FileSize(*Request.AbsolutePath)!=VerifiedSize ||
      IFileManager::Get().GetTimeStamp(*Request.AbsolutePath)!=VerifiedTime) {
   Error=TEXT("Source changed during import");
  } else if (Physics.LoadFromFile(Request.BindingPhysicsPath,Error)
      && Bindings.Load(Physics,VerifiedSha,Asset->SplatCount,Error)
      && Bindings.BuildRendererOrder(PackedToSource,DiagnosticPackedOwners,Error)) {
   DiagnosticSimilarity=Bindings.GetSimilarity();
   UE_LOG(LogTemp,Display,TEXT("Binding diagnostics: %d/%d bound; CPU packed-order buffer %lld bytes; GPU deformation not enabled"),
       Bindings.GetBoundCount(),Bindings.Num(),static_cast<long long>(DiagnosticPackedOwners.Num())*sizeof(int32));
  }
  if (!Error.IsEmpty()) {
   DiagnosticPackedOwners.Reset();
   UE_LOG(LogTemp,Warning,TEXT("Binding diagnostics rejected: %s; retaining static rendering"),*Error);
  }
  Asset->EnableLabSourceMapping(false);
 }
#endif
 // Upstream exposes no GPU completion notification. Do not claim GPU readiness.
 Status.State=ESplatLoadState::Submitted;
 Status.Phase=ESplatLoadPhase::Uploading;
 return true;
#else
 return Fail(TEXT("Guwinston plugin not installed in this lab"));
#endif
}
bool FGuwinstonRenderer::SetPlacement(const FTransform& Placement) {
 check(IsInGameThread());
 if (!Actor.IsValid() || Placement.ContainsNaN()) return false;
 FTransform T=Placement;
 T.SetScale3D(T.GetScale3D()*UnitScale);
 return Actor->SetActorTransform(T);
}
bool FGuwinstonRenderer::GetActiveCenter(FVector& Center) const {
 check(IsInGameThread());
 if (!Actor.IsValid() || !LocalBounds.IsValid || LocalBounds.Min.ContainsNaN() || LocalBounds.Max.ContainsNaN()) return false;
 Center=Actor->GetActorTransform().TransformPosition(LocalBounds.GetCenter());
 return !Center.ContainsNaN();
}
void FGuwinstonRenderer::Unload() {
 check(IsInGameThread());
 CancelLoad();
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 AsyncState->Trim(0);
#endif
 ReleaseActive();
}
void FGuwinstonRenderer::ReleaseActive() {
 check(IsInGameThread());
 LocalBounds=FBox(ForceInit);
 DiagnosticPackedOwners.Reset();
 DiagnosticSimilarity=FGaussianBindingSimilarity{};
 if (Actor.IsValid()) { Actor->Destroy(); Actor.Reset(); ReleaseFence.BeginFence(); }
#if SPLATVIEWER_WITH_GUWINSTON
 // The old scene proxy holds its own shared reference; its destruction is
 // deferred. Release the transient UObject's duplicate ownership now.
 if (auto* A=Cast<UGaussianSplatAsset>(RenderOnlyAsset.Get())) A->CompressedSplatData.Reset();
#endif
 RenderOnlyAsset.Reset();
 ++Status.RequestId; // invalidate all previous resource generations immediately
 Status.State=ESplatLoadState::Unloading;
 Status.Phase=ESplatLoadPhase::Releasing;
 Status.SplatCount=-1;
}
FSplatRendererStatus FGuwinstonRenderer::GetStatus() const {
 auto S=Status;
 if (S.State==ESplatLoadState::Unloading && ReleaseFence.IsFenceComplete()) { S.State=ESplatLoadState::Idle; S.Phase=ESplatLoadPhase::None; }
 return S;
}
bool FGuwinstonRenderer::CanPrepareAsync() const {
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 return true;
#else
 return false;
#endif
}

bool FGuwinstonRenderer::CanBeginPrepare() const {
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 return !AsyncState->IsPending() && ReleaseFence.IsFenceComplete() && WarmFence.IsFenceComplete();
#else
 return false;
#endif
}
int64 FGuwinstonRenderer::GetPreparedCacheBytes() const {
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 return AsyncState->CacheBytes;
#else
 return 0;
#endif
}
void FGuwinstonRenderer::SetPreparedCacheBudget(int64 Bytes) {
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 AsyncState->Budget=FMath::Clamp<int64>(Bytes,0,8ll*1024*1024*1024);
 AsyncState->Trim(AsyncState->EffectiveBudget());
#endif
}

bool FGuwinstonRenderer::BeginPrepare(const FSplatLoadRequest& Request,FString& Error) {
 check(IsInGameThread());
 Error.Reset();
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 if (AsyncState->IsPending()) { Error=TEXT("One CPU preparation already in flight"); return false; }
 if (!ReleaseFence.IsFenceComplete() || !WarmFence.IsFenceComplete()) { Error=TEXT("Previous render command release pending"); return false; }
 if (!World.IsValid() || !SupportsFile(Request.AbsolutePath) || FPaths::IsRelative(Request.AbsolutePath) ||
     !FPaths::FileExists(Request.AbsolutePath) || !Request.BindingPhysicsPath.IsEmpty() ||
     !FMath::IsFinite(Request.UniformSourceScale) || Request.UniformSourceScale<=0 ||
     Request.Placement.ContainsNaN()) { Error=TEXT("Invalid render-only preparation request"); return false; }
 AsyncState->Request=Request;
 AsyncState->bDiscard=false;
 AsyncState->bDecodeFailed=false;
 AsyncState->bWarmAttempted=false;
#if SPLATVIEWER_HAS_GPU_WARM
 AsyncState->WarmTicket.Reset();
#endif
 const FString Path=Request.AbsolutePath;
 const int64 Size=IFileManager::Get().FileSize(*Path);
 const FDateTime Stamp=IFileManager::Get().GetTimeStamp(*Path);
 if (Size<=0 || Size>512ll*1024*1024) { Error=TEXT("PLY file outside bounded input range"); return false; }
 AsyncState->RequestSize=Size; AsyncState->RequestStamp=Stamp;
 AsyncState->Trim(AsyncState->EffectiveBudget());
 AsyncState->CachedReady=AsyncState->Find(Path,Size,Stamp);
 if (AsyncState->CachedReady) return true;
 // Dedicated worker (upstream uses ParallelFor). No UObject, renderer
 // pointer, actor, world or callback captured across the thread boundary.
 int64 DiskBudget=0;
 FString DiskRoot;
#if SPLATVIEWER_HAS_DISK_CACHE
 int32 DiskMiB=0;
 if (!Request.bSpeculative && FParse::Value(FCommandLine::Get(),TEXT("PlyDiskCacheMiB="),DiskMiB)) {
  DiskBudget=int64(FMath::Clamp(DiskMiB,0,32768))*1024*1024;
  // Bump this namespace for every incompatible parser/quantizer/codec change.
  FString CacheBase=FPaths::Combine(FPlatformProcess::UserSettingsDir(),TEXT("Splatviewer/SplatPreparedCache"));
  FString Override;
  if (FParse::Value(FCommandLine::Get(),TEXT("PlyDiskCacheDir="),Override) && !Override.IsEmpty() && !FPaths::IsRelative(Override))
   CacheBase=Override;
  const auto& Engine=FEngineVersion::Current();
  const FString Namespace=FString::Printf(TEXT("guwinston-40e453e8bd6f058690e250c6d154237f80a5ed2b-v1-blake3-win64-ue%u.%u.%u-cl%u"),
   uint32(Engine.GetMajor()),uint32(Engine.GetMinor()),uint32(Engine.GetPatch()),Engine.GetChangelist());
  DiskRoot=FPaths::ConvertRelativePathToFull(FPaths::Combine(CacheBase,Namespace));
 }
#endif
 AsyncState->Future=Async(EAsyncExecution::Thread,[Path,Size,Stamp,DiskRoot,DiskBudget]() {
  if (Size!=IFileManager::Get().FileSize(*Path) || Stamp!=IFileManager::Get().GetTimeStamp(*Path))
   return TSharedPtr<FGaussianSplatCompressedData>();
  TSharedPtr<FGaussianSplatCompressedData> Packed;
#if SPLATVIEWER_HAS_DISK_CACHE
  if (DiskBudget>0) {
   const FString Key=FSplatPreparedDiskCache::SourceKey(Path,Size);
   if (FSplatPreparedDiskCache::ValidKey(Key)) {
    TArray<uint8> Blob;
    if (FSplatPreparedDiskCache::Load(DiskRoot,Key,DiskBudget,Blob))
     Packed=FGuwinstonPreparedDiskCodec::Decode(Blob);
    Blob.Empty();
    if (Packed) UE_LOG(LogTemp,Verbose,TEXT("Prepared SSD cache hit"));
    else {
#if defined(SPLATVIEWER_GUWINSTON_BINDING_MAPPING)
     Packed=UGaussianSplatAsset::PrepareLabPly(Path,nullptr,&Key);
#else
     Packed=UGaussianSplatAsset::PrepareLabPly(Path,&Key);
#endif
     // The loader verifies Key on the exact byte buffer before compression.
     if (Packed && Size==IFileManager::Get().FileSize(*Path) &&
         Stamp==IFileManager::Get().GetTimeStamp(*Path) &&
         FGuwinstonPreparedDiskCodec::Encode(*Packed,Blob)) {
      if (FSplatPreparedDiskCache::Store(DiskRoot,Key,DiskBudget,Blob))
       UE_LOG(LogTemp,Verbose,TEXT("Prepared SSD cache stored"));
     }
    }
   } else Packed=UGaussianSplatAsset::PrepareLabPly(Path);
  } else
#endif
  Packed=UGaussianSplatAsset::PrepareLabPly(Path);
  if (Size!=IFileManager::Get().FileSize(*Path) || Stamp!=IFileManager::Get().GetTimeStamp(*Path))
   Packed.Reset();
  return Packed;
 });
 return true;
#else
 Error=TEXT("Pinned async preparation patch not installed");
 return false;
#endif
}

bool FGuwinstonRenderer::CancelLoad() {
 check(IsInGameThread());
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 if (AsyncState->IsPending()) { AsyncState->bDiscard=true; return true; }
#endif
 return false;
}

void FGuwinstonRenderer::WarmPendingGpu() {
 check(IsInGameThread());
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION) && SPLATVIEWER_HAS_GPU_WARM
 if (!AsyncState->IsPending() || AsyncState->bDiscard || AsyncState->bWarmAttempted) return;
 if (AsyncState->Future.IsValid()) {
  if (!AsyncState->Future.IsReady()) return;
  AsyncState->CachedReady=AsyncState->Future.Get();
  AsyncState->Future=TFuture<TSharedPtr<FGaussianSplatCompressedData>>();
 }
 AsyncState->bWarmAttempted=true;
 auto& Packed=AsyncState->CachedReady;
 const FString& Path=AsyncState->Request.AbsolutePath;
 if (!Packed || !Packed->IsValid() ||
     AsyncState->RequestSize!=IFileManager::Get().FileSize(*Path) ||
     AsyncState->RequestStamp!=IFileManager::Get().GetTimeStamp(*Path)) {
  Packed.Reset(); AsyncState->bDecodeFailed=true; return;
 }
 auto Ticket=MakeShared<FGaussianSplatLabWarmTicket,ESPMode::ThreadSafe>();
 if (QueueGaussianSplatLabGpuWarm(Packed,Ticket)) {
  AsyncState->WarmTicket=Ticket;
  AsyncState->WarmStartSeconds=FPlatformTime::Seconds();
  WarmFence.BeginFence();
 }
#endif
}

EPreparedPoll FGuwinstonRenderer::PollPrepared(const FTransform& Placement,FString& Error,bool bCacheOnly) {
 check(IsInGameThread());
 Error.Reset();
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 if (!AsyncState->IsPending()) { Error=TEXT("No preparation pending"); return EPreparedPoll::Failed; }
 if (AsyncState->Future.IsValid() && !AsyncState->Future.IsReady()) return EPreparedPoll::Pending;
 if (!WarmFence.IsFenceComplete()) return EPreparedPoll::Pending;
#if SPLATVIEWER_HAS_GPU_WARM
 if (AsyncState->WarmTicket && !AsyncState->bDiscard) {
  const auto State=AsyncState->WarmTicket->State.Load();
  if (State==ELabGpuWarmState::Pending) {
   if (FPlatformTime::Seconds()-AsyncState->WarmStartSeconds<2.) return EPreparedPoll::Pending;
   AsyncState->WarmTicket.Reset();
   AsyncState->CachedReady.Reset();
   AsyncState->bDecodeFailed=false;
   Error=TEXT("GPU upload acknowledgement timed out; previous frame retained");
   return EPreparedPoll::Failed;
  }
  if (State==ELabGpuWarmState::Rejected)
   UE_LOG(LogTemp,Verbose,TEXT("Static GPU prewarm rejected; ordinary submission path"));
 }
 AsyncState->WarmTicket.Reset(); // cancel/discard does not wait on GPU
#endif
 if (!AsyncState->bDiscard && !SubmissionFence.IsFenceComplete()) return EPreparedPoll::Pending;
 AsyncState->bDecodeFailed=false;
 auto Packed=MoveTemp(AsyncState->CachedReady);
 if (AsyncState->Future.IsValid()) {
  Packed=AsyncState->Future.Get();
  AsyncState->Future=TFuture<TSharedPtr<FGaussianSplatCompressedData>>();
 }
 if (AsyncState->bDiscard) return EPreparedPoll::Discarded;
 if (!Packed || !Packed->IsValid() || !World.IsValid() || Placement.ContainsNaN()) {
  Error=TEXT("Bounded PLY preparation rejected; previous asset retained");
  return EPreparedPoll::Failed;
 }
 const FSplatLoadRequest& Request=AsyncState->Request;
 if (AsyncState->RequestSize!=IFileManager::Get().FileSize(*Request.AbsolutePath) ||
     AsyncState->RequestStamp!=IFileManager::Get().GetTimeStamp(*Request.AbsolutePath)) {
  Error=TEXT("Source changed before publication"); return EPreparedPoll::Failed;
 }
 const int64 Limit=AsyncState->EffectiveBudget();
 if (bCacheOnly) {
  // Speculation may use spare capacity, but must not evict demand entries.
  if (AsyncState->TryRememberSpeculative(Request.AbsolutePath,AsyncState->RequestSize,AsyncState->RequestStamp,Packed,Limit))
   return EPreparedPoll::Cached;
  Error=TEXT("Speculative payload exceeds spare cache budget");
  return EPreparedPoll::Failed;
 }
 AsyncState->Remember(Request.AbsolutePath,AsyncState->RequestSize,AsyncState->RequestStamp,Packed,Limit);
 auto* A=World->SpawnActor<AGaussianSplatActor>();
 if (!A) { Error=TEXT("Actor creation failed"); return EPreparedPoll::Failed; }
 auto* Asset=NewObject<UGaussianSplatAsset>(A,NAME_None,RF_Transient);
 Asset->SourcePlyPath=Request.AbsolutePath;
 Asset->SplatCount=Packed->SplatCount;
 Asset->SHDegree=Packed->SHDegree;
 Asset->CompressedSplatData=MoveTemp(Packed);
 FTransform T=Placement;
 T.SetScale3D(T.GetScale3D()*Request.UniformSourceScale);
 if (!A->SetActorTransform(T)) { Asset->CompressedSplatData.Reset(); A->Destroy(); Error=TEXT("Placement failed"); return EPreparedPoll::Failed; }
 // Commit only after the new CPU payload and actor are valid. No serialized
 // copy, selection shell, collision proxy or shadow proxy in this path.
 ReleaseActive();
 const uint64 Id=Status.RequestId+1;
 Status=FSplatRendererStatus{};
 Status.RequestId=Id;
 Actor=A; RenderOnlyAsset=Asset; UnitScale=Request.UniformSourceScale;
 A->SetGaussianSplatAsset(Asset);
 SubmissionFence.BeginFence(); // render-command ordering only, not GPU completion
 LocalBounds=Asset->GetBounds();
 Status.SplatCount=Asset->SplatCount;
 Status.CpuResidentBytes=FGuwinstonAsyncState::PayloadBytes(*Asset->CompressedSplatData);
 Status.State=ESplatLoadState::Submitted;
 Status.Phase=ESplatLoadPhase::Uploading;
 return EPreparedPoll::Submitted;
#else
 Error=TEXT("Async preparation unavailable");
 return EPreparedPoll::Failed;
#endif
}

bool FGuwinstonRenderer::IsPreparedCached(const FString& Path) {
 check(IsInGameThread());
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 const int64 Size=IFileManager::Get().FileSize(*Path);
 return Size>0 && AsyncState->Find(Path,Size,IFileManager::Get().GetTimeStamp(*Path)).IsValid();
#else
 return false;
#endif
}
void FGuwinstonRenderer::Shutdown() {
 check(IsInGameThread());
#if SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
 if (AsyncState && AsyncState->Future.IsValid()) {
  AsyncState->bDiscard=true;
  AsyncState->Future.Wait(); // only shutdown drains an uncancellable upstream worker
  AsyncState->Future=TFuture<TSharedPtr<FGaussianSplatCompressedData>>();
 }
 if (AsyncState) AsyncState->Clear();
#endif
 WarmFence.Wait();
 Unload(); ReleaseFence.Wait(); SubmissionFence.Wait();
}

#if WITH_DEV_AUTOMATION_TESTS && SPLATVIEWER_WITH_GUWINSTON && defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
#include "Misc/AutomationTest.h"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FPreparedPayloadCacheTest,"Splatviewer.Streaming.PreparedPayloadCache",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FPreparedPayloadCacheTest::RunTest(const FString& Parameters) {
 FGuwinstonAsyncState S;
 auto P=MakeShared<FGaussianSplatCompressedData>();
 P->PackedPositions.SetNumZeroed(300);
 const int64 Bytes=FGuwinstonAsyncState::PayloadBytes(*P);
 const FDateTime Stamp(2026,1,1);
 S.Remember(TEXT("a"),1,Stamp,P,2*Bytes);
 S.Remember(TEXT("b"),1,Stamp,P,2*Bytes);
 TestTrue(TEXT("Hit refreshes LRU"),S.Find(TEXT("a"),1,Stamp).IsValid());
 S.Remember(TEXT("c"),1,Stamp,P,2*Bytes);
 TestFalse(TEXT("Evict least recently used"),S.Find(TEXT("b"),1,Stamp).IsValid());
 TestEqual(TEXT("Two cache entries charged"),S.CacheBytes,2*Bytes);
 TestFalse(TEXT("Speculation cannot evict demand entries"),S.TryRememberSpeculative(TEXT("d"),1,Stamp,P,2*Bytes));
 TestEqual(TEXT("Demand budget unchanged"),S.CacheBytes,2*Bytes);
 TestTrue(TEXT("Demand entries remain"),S.Find(TEXT("a"),1,Stamp).IsValid() && S.Find(TEXT("c"),1,Stamp).IsValid());
 TestTrue(TEXT("Spare budget admits speculation"),S.TryRememberSpeculative(TEXT("d"),1,Stamp,P,3*Bytes));
 TestEqual(TEXT("Speculative bytes charged"),S.CacheBytes,3*Bytes);
 TestFalse(TEXT("Source revision invalidates cache"),S.Find(TEXT("a"),2,Stamp).IsValid());
 S.Remember(TEXT("oversize"),1,Stamp,P,Bytes-1);
 TestEqual(TEXT("No over-budget entry"),S.CacheBytes,int64(0));
 S.Remember(TEXT("c"),1,Stamp,P,Bytes);
 S.Clear();
 TestEqual(TEXT("Clear releases cache accounting"),S.CacheBytes,int64(0));
 return true;
}
#endif
