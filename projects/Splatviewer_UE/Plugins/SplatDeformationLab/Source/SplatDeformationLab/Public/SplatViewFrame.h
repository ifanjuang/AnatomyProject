#pragma once

#include "SplatFaceResources.h"

class FRDGBuilder;

// The adapter attaches this identity only after source hash and Morton
// permutation validation. It is not proof of byte identity by itself.
// Reference path: one object, original chunk-local uint16 XYZ, 256 splats/chunk.
struct FSplatPackedRest
{
    FGuid BindingId;
    uint64 Generation = 0;
    uint32 SplatCount = 0;
    TRefCountPtr<FRDGPooledBuffer> Positions;
    TRefCountPtr<FRDGPooledBuffer> ChunkMins;
    TRefCountPtr<FRDGPooledBuffer> ChunkMaxs;
};

struct FSplatViewTicket
{
    FGuid Family;
    FGuid BindingId;
    FGuid View;
    uint64 Generation = 0;
    uint64 Step = 0;
    int32 ViewIndex = INDEX_NONE;

    bool operator==(const FSplatViewTicket& Other) const
    {
        return Family==Other.Family && BindingId==Other.BindingId &&
            View==Other.View && Generation==Other.Generation &&
            Step==Other.Step && ViewIndex==Other.ViewIndex;
    }
};

// Graph-local output; NEVER store raw RDG buffer refs across graph execution.
// Keys are ascending sortable uints of -camera-Z (far to near).
// UINT_MAX marks an unusable center; values remain object-local packed IDs.
// No compaction, sort, projected coverage or rasterization is performed.
struct FSplatViewDepthKeys
{
    FSplatViewTicket Ticket;
    const FRDGBuilder* Graph = nullptr;
    FRDGBufferRef Keys = nullptr;
    FRDGBufferRef Values = nullptr;
    uint32 Count = 0;
    FMatrix44f LocalToView = FMatrix44f::Identity;
};

// Sorted prefix is usable center depth only, NOT full frustum/alpha visibility.
// Keys and Values alias the in-place four-pass radix result. CountBuffer is
// one R32_UINT element; consume in the same graph with no CPU readback.
struct FSplatSortedDepth
{
    FSplatViewDepthKeys Sorted;
    FRDGBufferRef CountBuffer = nullptr;
};

// One object, one family, render thread. A successful latch is immutable.
// The scene adapter must construct one instance per view family and retain
// it through both view graphs. It must not latch again halfway through stereo.
class SPLATDEFORMATIONLAB_API FSplatViewFrame final
{
public:
    FSplatViewFrame() = default;
    FSplatViewFrame(const FSplatViewFrame&) = delete;
    FSplatViewFrame& operator=(const FSplatViewFrame&) = delete;

    bool Latch_RenderThread(const FSplatFaceResources& Resources,
        uint64 Generation, uint64 Step, const FSplatPackedRest& Rest,
        const FMatrix44f& LocalToWorld, int32 ViewCount, FString& Error);

    // Uses the third COLUMN of latched LocalToWorld * WorldToView, matching
    // Guwinston's row-vector convention. The placement cannot change between eyes.
    bool AddDepthKeys_RenderThread(FRDGBuilder& GraphBuilder, int32 ViewIndex,
        const FMatrix44f& WorldToView, FSplatViewDepthKeys& Out, FString& Error);

    static bool SupportsRadix_RenderThread();
    bool AddSortedDepth_RenderThread(FRDGBuilder& GraphBuilder, int32 ViewIndex,
        const FMatrix44f& WorldToView, FSplatSortedDepth& Out, FString& Error);
    bool MatchesSorted_RenderThread(const FRDGBuilder& GraphBuilder, int32 ViewIndex,
        const FMatrix44f& WorldToView, const FSplatSortedDepth& Result) const;

    bool Matches_RenderThread(const FRDGBuilder& GraphBuilder,
        int32 ViewIndex, const FMatrix44f& WorldToView, const FSplatViewDepthKeys& Result) const;

    // Copies owning pooled references for downstream consumers. This is the
    // exact same mechanical snapshot for all views of this family.
    bool GetSnapshot_RenderThread(FSplatFaceSnapshot& Out) const;

private:
    FGuid Family;
    FSplatFaceSnapshot Snapshot;
    FSplatPackedRest PackedRest;
    FMatrix44f Placement = FMatrix44f::Identity;
    TArray<FGuid> ViewTokens;
    TArray<FMatrix44f> ViewTransforms;
    TBitArray<> SortedViews;
    // Graph-local identity checks only; these non-owning pointers must never
    // be dereferenced after graph execution.
    TArray<FRDGBufferRef> SortedCounts;
};
