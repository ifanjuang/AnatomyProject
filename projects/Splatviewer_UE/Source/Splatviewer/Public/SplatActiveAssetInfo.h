#pragma once
#include "CoreMinimal.h"
#include "ISplatRenderer.h"
#include "SplatInspectorPolicy.h"

// Read-only game-thread snapshot. The library selection is never the active asset.
// "Submitted" is deliberately distinct from GPU-ready.
enum class ESplatActiveRepresentation : uint8 { None, StaticPly, PlySequence, AppearanceSplat, ObservedMesh };
struct FSplatActiveAssetInfo {
 ESplatActiveRepresentation Representation=ESplatActiveRepresentation::None;
 FString Path, GeometryEngine, Backend, Error, Warning, PendingPath;
 ESplatLoadState State=ESplatLoadState::Idle;
 int32 FrameIndex=INDEX_NONE, FrameCount=0;
 int64 SplatCount=-1, GpuBytes=-1, CpuBytes=-1, CacheBytes=-1;
 double FPS=0., SourceScale=1.;
 FVector DisplayScale=FVector::OneVector;
 bool bPlaying=false, bPending=false, bCanPlayback=false, bCanTransform=false;
 bool bAppearanceCandidate=false, bPhysicsCandidate=false;
 bool IsSequence() const { return Representation==ESplatActiveRepresentation::PlySequence && FrameCount>1; }
 bool CanStepFrame(int32 Delta) const {
  return SplatviewerUI::CanStepFrame(IsSequence(),bPending,FrameIndex,FrameCount,Delta);
 }
};
