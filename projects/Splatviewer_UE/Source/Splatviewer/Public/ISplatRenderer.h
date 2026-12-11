#pragma once
#include "CoreMinimal.h"

enum class ESplatLoadState : uint8 { Idle, Loading, Ready, Failed, Unloading, Cancelled, Submitted };
enum class ESplatLoadPhase : uint8 { None, Reading, Decoding, Preparing, Uploading, Releasing };
enum class ESplatDeformationState : uint8 { Unsupported, Unavailable, Preparing, Ready, Releasing, Failed };
struct FSplatDeformationStatus {
 ESplatDeformationState State=ESplatDeformationState::Unsupported;
 uint64 RequestId=0;
 uint64 BufferGeneration=0;
 int64 SplatCount=-1;
 FString Error;
 bool IsUsable(uint64 ExpectedRequestId) const {
  return State==ESplatDeformationState::Ready && RequestId==ExpectedRequestId && BufferGeneration!=0 && SplatCount>0;
 }
};
struct FSplatRendererCapabilities {
 TArray<FString> Extensions;
 bool bAsyncLoad = false;
 bool bCancellation = false;
 bool bTemporalPlayback = false;
 bool bDeformation = false;
};
struct FSplatLoadRequest {
 FString AbsolutePath;
 // Uniform scale multiplier applied exactly once after the backend's native
 // source-unit/axis import. Guwinston PLY import already converts meters to
 // UE centimeters and maps source/OpenCV axes to UE.
 double UniformSourceScale = 1.0;
 // Placement translation is in Unreal centimeters.
 FTransform Placement = FTransform::Identity;
 // Optional experimental CPU binding validation, not a request to enable GPU deformation.
 FString BindingPhysicsPath;
 // Speculative preparation must not populate or evict the persistent disk cache.
 bool bSpeculative=false;
};
struct FSplatRendererStatus {
 ESplatLoadState State = ESplatLoadState::Idle;
 ESplatLoadPhase Phase = ESplatLoadPhase::None;
 uint64 RequestId = 0;
 double Progress = -1.0; // Unknown, otherwise [0,1].
 FString Error;
 int64 CpuResidentBytes = -1;
 int64 GpuResidentBytes = -1;
 int64 SplatCount = -1;
};
// Game-thread contract. Ready requires completed GPU upload.
// Unload invalidates pending requests; Shutdown drains owned work.
// Unknown memory values must not be reported as zero.
class ISplatRenderer {
public:
 virtual ~ISplatRenderer() = default;
 virtual FName GetBackendName() const = 0;
 virtual FSplatRendererCapabilities GetCapabilities() const = 0;
 virtual bool SupportsFile(const FString& AbsolutePath) const = 0;
 virtual bool BeginLoad(const FSplatLoadRequest& Request) = 0;
 virtual bool CancelLoad() = 0;
 virtual bool SetPlacement(const FTransform& Placement) = 0;
 virtual void Unload() = 0;
 virtual FSplatRendererStatus GetStatus() const = 0;
 // Independent of load status. Ready means the backend has verified all required
 // deformation resources and their lifetime for this generation.
 virtual FSplatDeformationStatus GetDeformationStatus() const {
  FSplatDeformationStatus D; D.RequestId=GetStatus().RequestId; return D;
 }
 virtual void Shutdown() = 0;
};
