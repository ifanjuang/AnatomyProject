#pragma once

#include "CoreMinimal.h"
#include "RenderGraphResources.h"
#include "RHICommandList.h"

// All fields are explicit float4 records, no platform-specific matrix padding.
// Camera meters, scale-locked. RestOrigin.w = 1 for a usable face, 0 otherwise.
// The simulation producer is responsible for regional contact/topology validity.
struct FSplatFaceFrame
{
    FVector4f RestOrigin;
    FVector4f CurrentOrigin;
    FVector4f GradientRow0;
    FVector4f GradientRow1;
    FVector4f GradientRow2;
};
static_assert(sizeof(FSplatFaceFrame) == 5 * sizeof(FVector4f));

struct FSplatFrameTransform
{
    float Scale = 1.f;
    FVector3f Translation = FVector3f::ZeroVector;
    FVector3f RotationRows[3] = { FVector3f(1,0,0), FVector3f(0,1,0), FVector3f(0,0,1) };
    bool IsValid() const;
    bool SameCalibration(const FSplatFrameTransform& Other) const;
};

// Immutable snapshot owns pooled resources. It is not a GPU fence/readiness claim.
// Consumers must register them in their own RDG graph and match generation + step.
// Owners are i32 packed order; affine rows are float4 (J row xyz, translation w).
struct FSplatFaceSnapshot
{
    FGuid BindingId; // unique per successful Begin, also identifies packed ordering
    uint64 Generation = 0;
    uint64 Step = 0;
    uint32 SplatCount = 0;
    uint32 FaceCount = 0;
    uint32 RegionCount = 0;
    TRefCountPtr<FRDGPooledBuffer> Owners;
    TRefCountPtr<FRDGPooledBuffer> AffineRows;
    TRefCountPtr<FRDGPooledBuffer> ValidFaces;
    // 0=never qualified/rest, 1=fresh, >=2=held (consecutive held submissions + 1).
    TRefCountPtr<FRDGPooledBuffer> FaceStates;

    bool Matches(uint64 InGeneration, uint64 InStep) const
    {
        return BindingId.IsValid() && Generation != 0 && Generation == InGeneration && Step == InStep &&
            SplatCount > 0 && FaceCount > 0 && Owners.IsValid() &&
            AffineRows.IsValid() && ValidFaces.IsValid() && FaceStates.IsValid();
    }
};

// Render-thread-only resource manager. Uses separate, submitted RDG graphs on
// the graphics pipeline; callers must not invoke it inside another active graph.
// No raw RDG refs are retained. Begin/Submit/Reset must be serialized on RT.
// Use a monotonically increasing asset generation and simulation step; after
// invalidation old snapshots are rejected by Acquire. Existing snapshots are
// strong references, not revocable pointers: consumers must recheck identity.
class SPLATDEFORMATIONLAB_API FSplatFaceResources
{
public:
    bool Begin_RenderThread(FRHICommandListImmediate& RHICmdList, uint64 Generation,
        TConstArrayView<int32> PackedOwners, uint32 FaceCount, FString& Error,
        TConstArrayView<uint32> FaceRegions = {});
    bool Submit_RenderThread(FRHICommandListImmediate& RHICmdList, uint64 Generation,
        uint64 Step, TConstArrayView<FSplatFaceFrame> Faces,
        const FSplatFrameTransform& Transform, FString& Error);
    bool Acquire_RenderThread(uint64 Generation, uint64 Step, FSplatFaceSnapshot& Out) const;
    FGuid GetBindingId_RenderThread(uint64 Generation) const;
    void Reset_RenderThread();

private:
    uint64 HighestGeneration = 0;
    TRefCountPtr<FRDGPooledBuffer> RegionIds;
    FSplatFrameTransform LockedTransform;
    bool bHasLockedTransform = false;
    FSplatFaceSnapshot Current;
};
