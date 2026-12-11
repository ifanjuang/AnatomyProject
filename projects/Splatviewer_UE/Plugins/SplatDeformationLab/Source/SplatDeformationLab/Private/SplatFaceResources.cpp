#include "SplatFaceResources.h"
#include "GlobalShader.h"
#include "RenderGraphBuilder.h"
#include "RenderGraphUtils.h"
#include "ShaderParameterStruct.h"
#include "RenderingThread.h"

namespace
{
constexpr uint32 ThreadsPerGroup = 64;
constexpr uint32 MaxFaces = 65535u * ThreadsPerGroup;
constexpr int32 MaxSplats = 50000000;

bool Finite3(const FVector3f& V)
{
    return FMath::IsFinite(V.X) && FMath::IsFinite(V.Y) && FMath::IsFinite(V.Z);
}

class FSplatFaceTransformCS : public FGlobalShader
{
    DECLARE_GLOBAL_SHADER(FSplatFaceTransformCS);
    SHADER_USE_PARAMETER_STRUCT(FSplatFaceTransformCS, FGlobalShader);
public:
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
        SHADER_PARAMETER(uint32, FaceCount)
        SHADER_PARAMETER(uint32, RegionCount)
        SHADER_PARAMETER(float, SourceScale)
        SHADER_PARAMETER(FVector3f, SourceTranslation)
        SHADER_PARAMETER(FVector3f, SourceRotation0)
        SHADER_PARAMETER(FVector3f, SourceRotation1)
        SHADER_PARAMETER(FVector3f, SourceRotation2)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<float4>, FaceFrames)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<uint>, FaceRegions)
        SHADER_PARAMETER_RDG_BUFFER_UAV(RWStructuredBuffer<uint>, RegionRejected)
        SHADER_PARAMETER_RDG_BUFFER_UAV(RWStructuredBuffer<float4>, OutAffineRows)
        SHADER_PARAMETER_RDG_BUFFER_UAV(RWStructuredBuffer<uint>, OutValidFaces)
    END_SHADER_PARAMETER_STRUCT()

    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& Parameters)
    {
        return IsFeatureLevelSupported(Parameters.Platform, ERHIFeatureLevel::SM6);
    }
};
IMPLEMENT_GLOBAL_SHADER(FSplatFaceTransformCS, "/Plugin/SplatDeformationLab/Private/SplatFaceTransform.usf", "MainCS", SF_Compute);

class FSplatResolveRegionsCS : public FGlobalShader
{
    DECLARE_GLOBAL_SHADER(FSplatResolveRegionsCS);
    SHADER_USE_PARAMETER_STRUCT(FSplatResolveRegionsCS,FGlobalShader);
public:
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters,)
        SHADER_PARAMETER(uint32,FaceCount)
        SHADER_PARAMETER(uint32,RegionCount)
        SHADER_PARAMETER(uint32,HasPrevious)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<uint>,FaceRegions)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<uint>,RegionRejected)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<float4>,CandidateRows)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<uint>,CandidateValid)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<float4>,PreviousRows)
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<uint>,PreviousStates)
        SHADER_PARAMETER_RDG_BUFFER_UAV(RWStructuredBuffer<float4>,OutRows)
        SHADER_PARAMETER_RDG_BUFFER_UAV(RWStructuredBuffer<uint>,OutValid)
        SHADER_PARAMETER_RDG_BUFFER_UAV(RWStructuredBuffer<uint>,OutStates)
    END_SHADER_PARAMETER_STRUCT()
    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters& Parameters)
    {
        return IsFeatureLevelSupported(Parameters.Platform,ERHIFeatureLevel::SM6);
    }
};
IMPLEMENT_GLOBAL_SHADER(FSplatResolveRegionsCS,"/Plugin/SplatDeformationLab/Private/SplatResolveRegions.usf","MainCS",SF_Compute);
}

bool FSplatFrameTransform::IsValid() const
{
    if (!FMath::IsFinite(Scale) || Scale < 1.e-6f || Scale > 1.e6f || !Finite3(Translation))
        return false;
    for (int32 I=0; I<3; ++I)
    {
        if (!Finite3(RotationRows[I])) return false;
        for (int32 J=0; J<3; ++J)
            if (!FMath::IsNearlyEqual(FVector3f::DotProduct(RotationRows[I],RotationRows[J]), I==J ? 1.f : 0.f, 1.e-4f))
                return false;
    }
    return FMath::IsNearlyEqual(FVector3f::DotProduct(RotationRows[0],
        FVector3f::CrossProduct(RotationRows[1],RotationRows[2])), 1.f, 1.e-4f);
}

bool FSplatFrameTransform::SameCalibration(const FSplatFrameTransform& Other) const
{
    return Scale==Other.Scale && Translation==Other.Translation &&
        RotationRows[0]==Other.RotationRows[0] &&
        RotationRows[1]==Other.RotationRows[1] &&
        RotationRows[2]==Other.RotationRows[2];
}

bool FSplatFaceResources::Begin_RenderThread(FRHICommandListImmediate& RHICmdList,
    uint64 Generation, TConstArrayView<int32> PackedOwners, uint32 FaceCount, FString& Error, TConstArrayView<uint32> FaceRegions)
{
    check(IsInRenderingThread());
    Error.Reset();
    if (Generation==0 || Generation<=HighestGeneration)
    {
        Error=TEXT("Stale or zero asset generation"); return false;
    }
    // A newer asset invalidates the previous one even when its upload fails.
    Reset_RenderThread();
    HighestGeneration=Generation;
    if (GMaxRHIFeatureLevel<ERHIFeatureLevel::SM6 || PackedOwners.Num()<=0 ||
        PackedOwners.Num()>MaxSplats || FaceCount==0 || FaceCount>MaxFaces)
    {
        Error=TEXT("Unsupported RHI or resource dimensions"); return false;
    }
    for (int32 Owner : PackedOwners)
    {
        if (Owner < -1 || (Owner>=0 && static_cast<uint32>(Owner)>=FaceCount))
        {
            Error=TEXT("Packed owner outside face range"); return false;
        }
    }

    // Default to a single coupled group, never guess anatomical isolation.
    TArray<uint32> Regions;
    if (FaceRegions.Num()==0)
        Regions.Init(0u,FaceCount);
    else if (FaceRegions.Num()==static_cast<int32>(FaceCount))
        Regions.Append(FaceRegions.GetData(),FaceRegions.Num());
    else { Error=TEXT("Invalid region map size"); return false; }
    uint32 RegionCount=1;
    for (uint32 Id : Regions)
    {
        if (Id>=FaceCount) { Error=TEXT("Invalid region ID"); return false; }
        RegionCount=FMath::Max(RegionCount,Id+1u);
    }

    FRDGBuilder GraphBuilder(RHICmdList);
    FRDGBufferRef RegionBuffer=GraphBuilder.CreateBuffer(
        FRDGBufferDesc::CreateStructuredDesc(sizeof(uint32),FaceCount),
        TEXT("SplatLab.FaceRegions"));
    GraphBuilder.QueueBufferUpload(RegionBuffer,Regions.GetData(),
        uint64(FaceCount)*sizeof(uint32),ERDGInitialDataFlags::None);
    TRefCountPtr<FRDGPooledBuffer> UploadedRegions;
    GraphBuilder.QueueBufferExtraction(RegionBuffer,&UploadedRegions);
    FRDGBufferRef Buffer=GraphBuilder.CreateBuffer(
        FRDGBufferDesc::CreateStructuredDesc(sizeof(int32),PackedOwners.Num()),
        TEXT("SplatLab.PackedOwners"));
    GraphBuilder.QueueBufferUpload(Buffer,PackedOwners.GetData(),
        uint64(PackedOwners.Num())*sizeof(int32),ERDGInitialDataFlags::None);
    TRefCountPtr<FRDGPooledBuffer> Uploaded;
    GraphBuilder.QueueBufferExtraction(Buffer,&Uploaded);
    GraphBuilder.Execute(); // extraction destination remains alive through Execute
    if (!Uploaded.IsValid() || !UploadedRegions.IsValid())
    {
        Error=TEXT("Owner buffer extraction failed"); return false;
    }
    Current.BindingId=FGuid::NewGuid();
    Current.Generation=Generation;
    Current.SplatCount=static_cast<uint32>(PackedOwners.Num());
    Current.FaceCount=FaceCount;
    Current.RegionCount=RegionCount;
    RegionIds=MoveTemp(UploadedRegions);
    Current.Owners=MoveTemp(Uploaded);
    return true;
}

bool FSplatFaceResources::Submit_RenderThread(FRHICommandListImmediate& RHICmdList,
    uint64 Generation,uint64 Step,TConstArrayView<FSplatFaceFrame> Faces,
    const FSplatFrameTransform& Transform,FString& Error)
{
    check(IsInRenderingThread());
    Error.Reset();
    if (Generation==0 || Current.Generation!=Generation || !Current.Owners.IsValid() ||
        Step==0 || Step<=Current.Step || Faces.Num()!=static_cast<int32>(Current.FaceCount) ||
        !Transform.IsValid() || !RegionIds.IsValid() ||
        (bHasLockedTransform && !LockedTransform.SameCalibration(Transform)))
    {
        Error=TEXT("Stale generation/step, mismatched face count or changed/invalid calibration"); return false;
    }

    FRDGBuilder GraphBuilder(RHICmdList);
    const uint32 Count=Current.FaceCount;
    FRDGBufferRef Input=GraphBuilder.CreateBuffer(
        FRDGBufferDesc::CreateStructuredDesc(sizeof(FVector4f),Count*5u),
        TEXT("SplatLab.FaceFrames"));
    GraphBuilder.QueueBufferUpload(Input,Faces.GetData(),
        uint64(Faces.Num())*sizeof(FSplatFaceFrame),ERDGInitialDataFlags::None);
    FRDGBufferRef Rows=GraphBuilder.CreateBuffer(
        FRDGBufferDesc::CreateStructuredDesc(sizeof(FVector4f),Count*3u),
        TEXT("SplatLab.FaceAffineRows"));
    FRDGBufferRef Valid=GraphBuilder.CreateBuffer(
        FRDGBufferDesc::CreateStructuredDesc(sizeof(uint32),Count),
        TEXT("SplatLab.ValidFaces"));
    FRDGBufferRef Regions=GraphBuilder.RegisterExternalBuffer(RegionIds);
    FRDGBufferRef Rejected=GraphBuilder.CreateBuffer(
        FRDGBufferDesc::CreateStructuredDesc(sizeof(uint32),Current.RegionCount),
        TEXT("SplatLab.RegionRejected"));
    FRDGBufferUAVRef RejectUAV=GraphBuilder.CreateUAV(Rejected);
    AddClearUAVPass(GraphBuilder,RejectUAV,0u,ERDGPassFlags::Compute);
    auto* P=GraphBuilder.AllocParameters<FSplatFaceTransformCS::FParameters>();
    P->FaceCount=Count;
    P->RegionCount=Current.RegionCount;
    P->FaceRegions=GraphBuilder.CreateSRV(Regions);
    P->RegionRejected=RejectUAV;
    P->SourceScale=Transform.Scale;
    P->SourceTranslation=Transform.Translation;
    P->SourceRotation0=Transform.RotationRows[0];
    P->SourceRotation1=Transform.RotationRows[1];
    P->SourceRotation2=Transform.RotationRows[2];
    P->FaceFrames=GraphBuilder.CreateSRV(Input);
    P->OutAffineRows=GraphBuilder.CreateUAV(Rows);
    P->OutValidFaces=GraphBuilder.CreateUAV(Valid);
    TShaderMapRef<FSplatFaceTransformCS> Shader(GetGlobalShaderMap(GMaxRHIFeatureLevel));
    FComputeShaderUtils::AddPass(GraphBuilder,RDG_EVENT_NAME("SplatLab.FaceTransport"),
        ERDGPassFlags::Compute,Shader,P,FIntVector(FMath::DivideAndRoundUp(Count,ThreadsPerGroup),1,1));

    FRDGBufferRef ResolvedRows=GraphBuilder.CreateBuffer(
        FRDGBufferDesc::CreateStructuredDesc(sizeof(FVector4f),Count*3u),TEXT("SplatLab.ResolvedRows"));
    FRDGBufferRef ResolvedValid=GraphBuilder.CreateBuffer(
        FRDGBufferDesc::CreateStructuredDesc(sizeof(uint32),Count),TEXT("SplatLab.ResolvedValid"));
    FRDGBufferRef ResolvedStates=GraphBuilder.CreateBuffer(
        FRDGBufferDesc::CreateStructuredDesc(sizeof(uint32),Count),TEXT("SplatLab.FaceStates"));
    const bool bPrevious=Current.Step!=0 && Current.AffineRows.IsValid() && Current.FaceStates.IsValid();
    auto* Q=GraphBuilder.AllocParameters<FSplatResolveRegionsCS::FParameters>();
    Q->FaceCount=Count;
    Q->RegionCount=Current.RegionCount;
    Q->HasPrevious=bPrevious ? 1u : 0u;
    Q->FaceRegions=GraphBuilder.CreateSRV(Regions);
    Q->RegionRejected=GraphBuilder.CreateSRV(Rejected);
    Q->CandidateRows=GraphBuilder.CreateSRV(Rows);
    Q->CandidateValid=GraphBuilder.CreateSRV(Valid);
    Q->PreviousRows=GraphBuilder.CreateSRV(bPrevious ? GraphBuilder.RegisterExternalBuffer(Current.AffineRows) : Rows);
    Q->PreviousStates=GraphBuilder.CreateSRV(bPrevious ? GraphBuilder.RegisterExternalBuffer(Current.FaceStates) : Valid);
    Q->OutRows=GraphBuilder.CreateUAV(ResolvedRows);
    Q->OutValid=GraphBuilder.CreateUAV(ResolvedValid);
    Q->OutStates=GraphBuilder.CreateUAV(ResolvedStates);
    TShaderMapRef<FSplatResolveRegionsCS> ResolveShader(GetGlobalShaderMap(GMaxRHIFeatureLevel));
    FComputeShaderUtils::AddPass(GraphBuilder,RDG_EVENT_NAME("SplatLab.ResolveRegions"),
        ERDGPassFlags::Compute,ResolveShader,Q,FIntVector(FMath::DivideAndRoundUp(Count,ThreadsPerGroup),1,1));

    TRefCountPtr<FRDGPooledBuffer> NextRows,NextValid,NextStates;
    GraphBuilder.QueueBufferExtraction(ResolvedRows,&NextRows);
    GraphBuilder.QueueBufferExtraction(ResolvedValid,&NextValid);
    GraphBuilder.QueueBufferExtraction(ResolvedStates,&NextStates);
    GraphBuilder.Execute();
    if (!NextRows.IsValid() || !NextValid.IsValid() || !NextStates.IsValid())
    {
        Error=TEXT("Face frame extraction failed"); return false;
    }
    // Never mutate previous snapshots. Their pooled refs remain alive until
    // consumers release them. This is submission, not GPU completion.
    Current.Step=Step;
    Current.AffineRows=MoveTemp(NextRows);
    Current.ValidFaces=MoveTemp(NextValid);
    Current.FaceStates=MoveTemp(NextStates);
    LockedTransform=Transform;
    bHasLockedTransform=true;
    return true;
}

bool FSplatFaceResources::Acquire_RenderThread(uint64 Generation,uint64 Step,FSplatFaceSnapshot& Out) const
{
    check(IsInRenderingThread());
    Out=FSplatFaceSnapshot{};
    if (!Current.Matches(Generation,Step) || Step==0) return false;
    Out=Current;
    return true;
}

FGuid FSplatFaceResources::GetBindingId_RenderThread(uint64 Generation) const
{
    check(IsInRenderingThread());
    return Generation!=0 && Current.Generation==Generation ? Current.BindingId : FGuid{};
}

void FSplatFaceResources::Reset_RenderThread()
{
    check(IsInRenderingThread());
    Current=FSplatFaceSnapshot{};
    RegionIds.SafeRelease();
    bHasLockedTransform=false;
    LockedTransform=FSplatFrameTransform{};
    // HighestGeneration deliberately survives reset to prevent stale requests.
}
