#include "SplatViewFrame.h"
#include "GlobalShader.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "ShaderParameterStruct.h"
#include "RenderingThread.h"
#if defined(SPLATLAB_WITH_GUWINSTON_RADIX) && SPLATLAB_WITH_GUWINSTON_RADIX
#include "SplatLabRadixBridge.h"
#endif

namespace
{
constexpr uint32 ChunkSize=256u;
constexpr uint32 Threads=64u;
constexpr uint32 MaxGroups=65535u;
constexpr int32 MaxViews=16;

class FSplatDepthKeysCS : public FGlobalShader
{
    DECLARE_GLOBAL_SHADER(FSplatDepthKeysCS);
    SHADER_USE_PARAMETER_STRUCT(FSplatDepthKeysCS,FGlobalShader);
public:
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters,)
        SHADER_PARAMETER(uint32,SplatCount)
        SHADER_PARAMETER(uint32,FaceCount)
        SHADER_PARAMETER(uint32,DispatchOffset)
        SHADER_PARAMETER(FVector4f,LocalDepth)
        SHADER_PARAMETER_RDG_BUFFER_SRV(Buffer<uint>,PackedPositions)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<float4>,ChunkMins)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<float4>,ChunkMaxs)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<int>,Owners)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<float4>,AffineRows)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<uint>,ValidFaces)
        SHADER_PARAMETER_RDG_BUFFER_UAV(RWBuffer<uint>,OutKeys)
        SHADER_PARAMETER_RDG_BUFFER_UAV(RWBuffer<uint>,OutValues)
    END_SHADER_PARAMETER_STRUCT()

    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& Parameters)
    {
        return IsFeatureLevelSupported(Parameters.Platform,ERHIFeatureLevel::SM6);
    }
};
IMPLEMENT_GLOBAL_SHADER(FSplatDepthKeysCS,"/Plugin/SplatDeformationLab/Private/SplatDepthKeys.usf","MainCS",SF_Compute);

class FSplatSortedPrefixCS : public FGlobalShader
{
    DECLARE_GLOBAL_SHADER(FSplatSortedPrefixCS);
    SHADER_USE_PARAMETER_STRUCT(FSplatSortedPrefixCS,FGlobalShader);
public:
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters,)
        SHADER_PARAMETER(uint32,SplatCount)
        SHADER_PARAMETER_RDG_BUFFER_SRV(Buffer<uint>,SortedKeys)
        SHADER_PARAMETER_RDG_BUFFER_UAV(RWBuffer<uint>,OutCount)
    END_SHADER_PARAMETER_STRUCT()
    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& Parameters)
    {
        return IsFeatureLevelSupported(Parameters.Platform,ERHIFeatureLevel::SM6);
    }
};
IMPLEMENT_GLOBAL_SHADER(FSplatSortedPrefixCS,"/Plugin/SplatDeformationLab/Private/SplatSortedPrefix.usf","MainCS",SF_Compute);

bool FiniteAffine(const FMatrix44f& M)
{
    for (int32 R=0;R<4;++R)
        for (int32 C=0;C<4;++C)
            if (!FMath::IsFinite(M.M[R][C])) return false;
    return M.M[0][3]==0.f && M.M[1][3]==0.f && M.M[2][3]==0.f && M.M[3][3]==1.f;
}

bool SameMatrix(const FMatrix44f& A,const FMatrix44f& B)
{
    for (int32 R=0;R<4;++R)
        for (int32 C=0;C<4;++C)
            if (A.M[R][C]!=B.M[R][C]) return false;
    return true;
}

bool FiniteDepth(const FVector4f& V)
{
    return FMath::IsFinite(V.X) && FMath::IsFinite(V.Y) &&
        FMath::IsFinite(V.Z) && FMath::IsFinite(V.W) &&
        (V.X!=0.f || V.Y!=0.f || V.Z!=0.f);
}

bool Layout(FRDGBufferRef Buffer,uint32 Stride,uint32 Count,bool bStructured)
{
    return Buffer && Buffer->Desc.BytesPerElement==Stride &&
        Buffer->Desc.NumElements==Count &&
        EnumHasAnyFlags(Buffer->Desc.Usage,EBufferUsageFlags::StructuredBuffer)==bStructured;
}
}

bool FSplatViewFrame::Latch_RenderThread(const FSplatFaceResources& Resources,
    uint64 Generation,uint64 Step,const FSplatPackedRest& Rest,const FMatrix44f& LocalToWorld,int32 ViewCount,FString& Error)
{
    check(IsInRenderingThread());
    Error.Reset();
    if (Family.IsValid())
    {
        Error=TEXT("Cannot replace a latched view family"); return false;
    }
    FSplatFaceSnapshot Candidate;
    if (ViewCount<=0 || ViewCount>MaxViews || !FiniteAffine(LocalToWorld) ||
        !Resources.Acquire_RenderThread(Generation,Step,Candidate) ||
        Rest.BindingId!=Candidate.BindingId || Rest.Generation!=Generation ||
        Rest.SplatCount!=Candidate.SplatCount || !Rest.Positions.IsValid() ||
        !Rest.ChunkMins.IsValid() || !Rest.ChunkMaxs.IsValid())
    {
        Error=TEXT("View family rest geometry or snapshot identity mismatch"); return false;
    }
    Family=FGuid::NewGuid();
    Snapshot=MoveTemp(Candidate);
    PackedRest=Rest;
    Placement=LocalToWorld;
    ViewTokens.SetNum(ViewCount);
    ViewTransforms.Init(FMatrix44f::Identity,ViewCount);
    SortedViews.Init(false,ViewCount);
    SortedCounts.Init(nullptr,ViewCount);
    return true;
}

bool FSplatViewFrame::AddDepthKeys_RenderThread(FRDGBuilder& GraphBuilder,int32 ViewIndex,
    const FMatrix44f& WorldToView,FSplatViewDepthKeys& Out,FString& Error)
{
    check(IsInRenderingThread());
    Out=FSplatViewDepthKeys{};
    Error.Reset();
    if (!Family.IsValid() || !ViewTokens.IsValidIndex(ViewIndex) ||
        ViewTokens[ViewIndex].IsValid() || !FiniteAffine(WorldToView) ||
        GMaxRHIFeatureLevel<ERHIFeatureLevel::SM6)
    {
        Error=TEXT("Invalid, unsupported or already queued view"); return false;
    }

    const FMatrix44f LocalToView=Placement*WorldToView;
    const FVector4f LocalDepth(LocalToView.M[0][2],LocalToView.M[1][2],LocalToView.M[2][2],LocalToView.M[3][2]);
    if (!FiniteAffine(LocalToView) || !FiniteDepth(LocalDepth))
    {
        Error=TEXT("Invalid local-to-view transform"); return false;
    }

    const uint32 N=Snapshot.SplatCount,M=Snapshot.FaceCount;
    const uint32 Chunks=FMath::DivideAndRoundUp(N,ChunkSize);
    FRDGBufferRef Positions=GraphBuilder.RegisterExternalBuffer(PackedRest.Positions);
    FRDGBufferRef Mins=GraphBuilder.RegisterExternalBuffer(PackedRest.ChunkMins);
    FRDGBufferRef Maxs=GraphBuilder.RegisterExternalBuffer(PackedRest.ChunkMaxs);
    FRDGBufferRef Owners=GraphBuilder.RegisterExternalBuffer(Snapshot.Owners);
    FRDGBufferRef Rows=GraphBuilder.RegisterExternalBuffer(Snapshot.AffineRows);
    FRDGBufferRef Valid=GraphBuilder.RegisterExternalBuffer(Snapshot.ValidFaces);
    if (!Layout(Positions,sizeof(uint16),3u*N,false) ||
        !Layout(Mins,sizeof(FVector4f),Chunks,true) ||
        !Layout(Maxs,sizeof(FVector4f),Chunks,true) ||
        !Layout(Owners,sizeof(int32),N,true) ||
        !Layout(Rows,sizeof(FVector4f),3u*M,true) ||
        !Layout(Valid,sizeof(uint32),M,true))
    {
        Error=TEXT("Unexpected object-local packed stream layout"); return false;
    }

    FRDGBufferDesc KeyDesc=FRDGBufferDesc::CreateBufferDesc(sizeof(uint32),N);
    KeyDesc.Usage |= EBufferUsageFlags::UnorderedAccess | EBufferUsageFlags::ShaderResource;
    FRDGBufferRef Keys=GraphBuilder.CreateBuffer(KeyDesc,TEXT("SplatLab.ViewDepthKeys"));
    FRDGBufferRef Values=GraphBuilder.CreateBuffer(KeyDesc,TEXT("SplatLab.ViewDepthValues"));
    auto* PosSRV=GraphBuilder.CreateSRV(FRDGBufferSRVDesc(Positions,PF_R16_UINT));
    auto* MinSRV=GraphBuilder.CreateSRV(Mins);
    auto* MaxSRV=GraphBuilder.CreateSRV(Maxs);
    auto* OwnerSRV=GraphBuilder.CreateSRV(Owners);
    auto* RowSRV=GraphBuilder.CreateSRV(Rows);
    auto* ValidSRV=GraphBuilder.CreateSRV(Valid);
    auto* KeyUAV=GraphBuilder.CreateUAV(FRDGBufferUAVDesc(Keys,PF_R32_UINT));
    auto* ValueUAV=GraphBuilder.CreateUAV(FRDGBufferUAVDesc(Values,PF_R32_UINT));

    TShaderMapRef<FSplatDepthKeysCS> Shader(GetGlobalShaderMap(GMaxRHIFeatureLevel));
    for (uint32 Offset=0;Offset<N;)
    {
        const uint32 Groups=FMath::Min(MaxGroups,FMath::DivideAndRoundUp(N-Offset,Threads));
        auto* P=GraphBuilder.AllocParameters<FSplatDepthKeysCS::FParameters>();
        P->SplatCount=N; P->FaceCount=M; P->DispatchOffset=Offset; P->LocalDepth=LocalDepth;
        P->PackedPositions=PosSRV; P->ChunkMins=MinSRV; P->ChunkMaxs=MaxSRV;
        P->Owners=OwnerSRV; P->AffineRows=RowSRV; P->ValidFaces=ValidSRV;
        P->OutKeys=KeyUAV; P->OutValues=ValueUAV;
        FComputeShaderUtils::AddPass(GraphBuilder,RDG_EVENT_NAME("SplatLab.ViewDepthKeys"),
            ERDGPassFlags::Compute,Shader,P,FIntVector(Groups,1,1));
        Offset+=Groups*Threads;
    }

    ViewTokens[ViewIndex]=FGuid::NewGuid();
    ViewTransforms[ViewIndex]=WorldToView;
    Out.Ticket={Family,Snapshot.BindingId,ViewTokens[ViewIndex],Snapshot.Generation,Snapshot.Step,ViewIndex};
    Out.Graph=&GraphBuilder;
    Out.Keys=Keys; Out.Values=Values; Out.Count=N; Out.LocalToView=LocalToView;
    return true;
}

bool FSplatViewFrame::SupportsRadix_RenderThread()
{
    check(IsInRenderingThread());
#if defined(SPLATLAB_WITH_GUWINSTON_RADIX) && SPLATLAB_WITH_GUWINSTON_RADIX
    return SplatLabRadixBridge::IsSupported_RenderThread();
#else
    return false;
#endif
}

bool FSplatViewFrame::AddSortedDepth_RenderThread(FRDGBuilder& GraphBuilder,int32 ViewIndex,
    const FMatrix44f& WorldToView,FSplatSortedDepth& Out,FString& Error)
{
    check(IsInRenderingThread());
    Out=FSplatSortedDepth{};
    Error.Reset();
#if defined(SPLATLAB_WITH_GUWINSTON_RADIX) && SPLATLAB_WITH_GUWINSTON_RADIX
    if (!SupportsRadix_RenderThread())
    { Error=TEXT("Pinned radix bridge unsupported on this RHI"); return false; }
    FSplatViewDepthKeys Depth;
    if (!AddDepthKeys_RenderThread(GraphBuilder,ViewIndex,WorldToView,Depth,Error)) return false;
    if (!SplatLabRadixBridge::Enqueue_RenderThread(GraphBuilder,Depth.Keys,Depth.Values,Depth.Count))
    { Error=TEXT("Pinned radix rejected the depth streams; abandon this view"); return false; }
    FRDGBufferDesc Desc=FRDGBufferDesc::CreateBufferDesc(sizeof(uint32),1);
    Desc.Usage |= EBufferUsageFlags::ShaderResource | EBufferUsageFlags::UnorderedAccess;
    FRDGBufferRef Count=GraphBuilder.CreateBuffer(Desc,TEXT("SplatLab.UsableCenterCount"));
    auto* P=GraphBuilder.AllocParameters<FSplatSortedPrefixCS::FParameters>();
    P->SplatCount=Depth.Count;
    P->SortedKeys=GraphBuilder.CreateSRV(FRDGBufferSRVDesc(Depth.Keys,PF_R32_UINT));
    P->OutCount=GraphBuilder.CreateUAV(FRDGBufferUAVDesc(Count,PF_R32_UINT));
    TShaderMapRef<FSplatSortedPrefixCS> Shader(GetGlobalShaderMap(GMaxRHIFeatureLevel));
    FComputeShaderUtils::AddPass(GraphBuilder,RDG_EVENT_NAME("SplatLab.SortedPrefix"),
        ERDGPassFlags::Compute,Shader,P,FIntVector(1,1,1));
    SortedViews[ViewIndex]=true;
    SortedCounts[ViewIndex]=Count;
    Out.Sorted=Depth; Out.CountBuffer=Count;
    return true;
#else
    Error=TEXT("Prepare the lab with -WithRadixBridge"); return false;
#endif
}

bool FSplatViewFrame::MatchesSorted_RenderThread(const FRDGBuilder& GraphBuilder,int32 ViewIndex,
    const FMatrix44f& WorldToView,const FSplatSortedDepth& Result) const
{
    check(IsInRenderingThread());
    return ViewTokens.IsValidIndex(ViewIndex) && SortedViews[ViewIndex] &&
        Result.CountBuffer && Result.CountBuffer==SortedCounts[ViewIndex] &&
        Matches_RenderThread(GraphBuilder,ViewIndex,WorldToView,Result.Sorted);
}

bool FSplatViewFrame::Matches_RenderThread(const FRDGBuilder& GraphBuilder,int32 ViewIndex,
    const FMatrix44f& WorldToView,const FSplatViewDepthKeys& Result) const
{
    check(IsInRenderingThread());
    if (!Family.IsValid() || !ViewTokens.IsValidIndex(ViewIndex) || !ViewTokens[ViewIndex].IsValid())
        return false;
    const FSplatViewTicket Expected={Family,Snapshot.BindingId,ViewTokens[ViewIndex],
        Snapshot.Generation,Snapshot.Step,ViewIndex};
    // No dereference of potentially stale graph-local buffers. The caller must
    // use this only while building the original graph; not after Execute.
    return SameMatrix(WorldToView,ViewTransforms[ViewIndex]) &&
        SameMatrix(Result.LocalToView,Placement*WorldToView) &&
        Result.Ticket==Expected && Result.Graph==&GraphBuilder &&
        Result.Keys && Result.Values && Result.Count==Snapshot.SplatCount;
}

bool FSplatViewFrame::GetSnapshot_RenderThread(FSplatFaceSnapshot& Out) const
{
    check(IsInRenderingThread());
    Out=FSplatFaceSnapshot{};
    if (!Family.IsValid()) return false;
    Out=Snapshot;
    return true;
}
