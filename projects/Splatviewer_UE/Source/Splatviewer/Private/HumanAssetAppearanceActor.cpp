#include "HumanAssetAppearanceActor.h"

#include "Components/DynamicMeshComponent.h"
#include "Components/SceneComponent.h"
#include "DynamicMesh/DynamicMesh3.h"
#include "DynamicMesh/DynamicMeshAttributeSet.h"
#include "DynamicMesh/MeshNormals.h"
#include "Engine/Engine.h"
#include "GuwinstonRenderer.h"
#include "ImageCore.h"
#include "ImageUtils.h"
#include "Misc/Paths.h"

using namespace UE::Geometry;

namespace
{
constexpr double MetersToCentimeters = 100.0;

FVector3d CameraMetersToUnrealCentimeters(const FVector3f& P)
{
    return FVector3d(
        double(P.Z) * MetersToCentimeters,
        double(P.X) * MetersToCentimeters,
        -double(P.Y) * MetersToCentimeters
    );
}

FColor SampleSourceColorNearest(
    const FImage& Image,
    const FVector2f& UV
)
{
    if (Image.SizeX <= 0
        || Image.SizeY <= 0
        || Image.Format != ERawImageFormat::BGRA8)
    {
        return FColor::White;
    }

    const float U = FMath::Clamp(UV.X, 0.0f, 1.0f);
    const float V = FMath::Clamp(UV.Y, 0.0f, 1.0f);
    const int32 X = FMath::Clamp(
        FMath::RoundToInt(U * float(FMath::Max(0, Image.SizeX - 1))),
        0,
        Image.SizeX - 1
    );
    const int32 Y = FMath::Clamp(
        FMath::RoundToInt(V * float(FMath::Max(0, Image.SizeY - 1))),
        0,
        Image.SizeY - 1
    );

    const TArrayView64<const FColor> Pixels = Image.AsBGRA8();
    const int64 Index = int64(Y) * int64(Image.SizeX) + int64(X);
    return Index >= 0 && Index < Pixels.Num()
        ? Pixels[Index]
        : FColor::White;
}
}

AHumanAssetAppearanceActor::AHumanAssetAppearanceActor()
{
    PrimaryActorTick.bCanEverTick = true;

    SceneRoot = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
    SetRootComponent(SceneRoot);

    MeshComponent = CreateDefaultSubobject<UDynamicMeshComponent>(
        TEXT("AppearanceMesh")
    );
    MeshComponent->SetupAttachment(SceneRoot);
    MeshComponent->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    MeshComponent->SetGenerateOverlapEvents(false);
    MeshComponent->SetShadowsEnabled(false);
    MeshComponent->SetTwoSided(true);
    MeshComponent->SetColorOverrideMode(
        EDynamicMeshComponentColorOverrideMode::VertexColors
    );
    MeshComponent->SetVertexColorSpaceTransformMode(
        EDynamicMeshVertexColorTransformMode::SRGBToLinear
    );

    if (GEngine && GEngine->VertexColorMaterial)
    {
        // Engine contract: this material renders vertex color as emissive.
        MeshComponent->SetOverrideRenderMaterial(GEngine->VertexColorMaterial);
    }

    MeshComponent->SetVisibility(false);
}

AHumanAssetAppearanceActor::~AHumanAssetAppearanceActor() = default;

void AHumanAssetAppearanceActor::EndPlay(
    const EEndPlayReason::Type EndPlayReason
)
{
    UnloadAppearance();
    Super::EndPlay(EndPlayReason);
}

void AHumanAssetAppearanceActor::Tick(float DeltaSeconds)
{
    Super::Tick(DeltaSeconds);
    (void)DeltaSeconds;

    if (!SplatRenderer)
    {
        return;
    }

    UpdateSplatPlacement();

    const FSplatRendererStatus RendererStatus = SplatRenderer->GetStatus();
    if (RendererStatus.State == ESplatLoadState::Failed)
    {
        SetFailed(
            RendererStatus.Error.IsEmpty()
                ? TEXT("Native splat renderer failed")
                : RendererStatus.Error
        );
    }
    else if (RendererStatus.State == ESplatLoadState::Ready)
    {
        State = EHumanAssetAppearanceState::Ready;
    }
    else if (RendererStatus.State == ESplatLoadState::Submitted
        || RendererStatus.State == ESplatLoadState::Loading)
    {
        State = EHumanAssetAppearanceState::Submitted;
    }
}

bool AHumanAssetAppearanceActor::LoadAppearanceAsset(
    const FString& FilePath
)
{
    UnloadAppearance();
    ++LoadGeneration;

    State = EHumanAssetAppearanceState::Loading;
    LastError.Reset();
    LastWarning.Reset();

    FString Error;
    if (!RuntimeAsset.LoadFromFile(FilePath, Error))
    {
        SetFailed(Error);
        return false;
    }

    if (RuntimeAsset.GetKind() != EHumanAssetRuntimeKind::Appearance)
    {
        SetFailed(
            TEXT("Human Asset container is not an Appearance (.sapp) asset")
        );
        return false;
    }

    LoadedAppearancePath = RuntimeAsset.GetFilePath();
    GeometryEngine = RuntimeAsset.GetGeometryEngine().ToLower();

    if (GeometryEngine == TEXT("sapiens"))
    {
        if (!BuildObservedSurfacePreview(Error))
        {
            SetFailed(Error);
            return false;
        }

        State = EHumanAssetAppearanceState::Ready;
        return true;
    }

    if (GeometryEngine == TEXT("ml_sharp"))
    {
        if (LoadNativeSplat(Error))
        {
            State = EHumanAssetAppearanceState::Submitted;
            return true;
        }

        // ml-sharp + DP2 may contain an observed structural surface.
        // This is a diagnostic fallback only; GS remains visual truth.
        if (HasObservedSurface())
        {
            LastWarning = FString::Printf(
                TEXT(
                    "Native ml-sharp renderer unavailable (%s). "
                    "Showing observed surface proxy."
                ),
                *Error
            );
            Error.Reset();

            if (BuildObservedSurfacePreview(Error))
            {
                State = EHumanAssetAppearanceState::Ready;
                return true;
            }
        }

        SetFailed(
            Error.IsEmpty()
                ? TEXT("Could not render ml-sharp Appearance")
                : Error
        );
        return false;
    }

    SetFailed(
        FString::Printf(
            TEXT("Unsupported Appearance geometry engine: %s"),
            *GeometryEngine
        )
    );
    return false;
}

void AHumanAssetAppearanceActor::UnloadAppearance()
{
    ++LoadGeneration;

    if (SplatRenderer)
    {
        SplatRenderer->Shutdown();
        SplatRenderer.Reset();
    }

    if (MeshComponent)
    {
        MeshComponent->SetVisibility(false);
        MeshComponent->SetMesh(FDynamicMesh3());
    }

    RuntimeAsset.Reset();
    State = EHumanAssetAppearanceState::Idle;
    GeometryEngine.Reset();
    LoadedAppearancePath.Reset();
    LastError.Reset();
    LastWarning.Reset();
    LastSplatPlacement = FTransform::Identity;
}

bool AHumanAssetAppearanceActor::HasObservedSurface() const
{
    return RuntimeAsset.FindChunk(TEXT("surface.vertices")) != nullptr
        && RuntimeAsset.FindChunk(TEXT("surface.faces")) != nullptr;
}

bool AHumanAssetAppearanceActor::BuildObservedSurfacePreview(
    FString& OutError
)
{
    OutError.Reset();

    TArray<FVector3f> Vertices;
    TArray<FIntVector> Faces;
    TArray<FVector2f> UVs;

    if (!RuntimeAsset.CopyFloat3Chunk(
        TEXT("surface.vertices"),
        Vertices,
        OutError
    ))
    {
        return false;
    }

    if (!RuntimeAsset.CopyInt3Chunk(
        TEXT("surface.faces"),
        Faces,
        OutError
    ))
    {
        return false;
    }

    FString UVError;
    const bool bHasUVs = RuntimeAsset.CopyFloat2Chunk(
        TEXT("surface.uv_source_top_left"),
        UVs,
        UVError
    ) && UVs.Num() == Vertices.Num();

    FImage SourceImage;
    bool bHasSourceImage = false;
    const FString SourcePath = RuntimeAsset.GetSourceImagePath();

    if (!SourcePath.IsEmpty() && FPaths::FileExists(SourcePath))
    {
        bHasSourceImage = FImageUtils::LoadImage(
            *SourcePath,
            SourceImage
        );

        if (bHasSourceImage)
        {
            SourceImage.ChangeFormat(
                ERawImageFormat::BGRA8,
                EGammaSpace::sRGB
            );
        }
    }

    if (!bHasSourceImage)
    {
        LastWarning = LastWarning.IsEmpty()
            ? FString::Printf(
                TEXT(
                    "Source image unavailable; observed surface preview "
                    "uses white vertex colors: %s"
                ),
                *SourcePath
            )
            : LastWarning
                + TEXT(
                    " Source image unavailable; vertex colors are white."
                );
    }

    FDynamicMesh3 Mesh;

    TArray<int32> VertexIds;
    VertexIds.SetNumUninitialized(Vertices.Num());

    for (int32 Index = 0; Index < Vertices.Num(); ++Index)
    {
        VertexIds[Index] = Mesh.AppendVertex(
            CameraMetersToUnrealCentimeters(Vertices[Index])
        );
    }

    int32 AcceptedTriangles = 0;
    int32 RejectedTriangles = 0;

    for (const FIntVector& Face : Faces)
    {
        if (!Vertices.IsValidIndex(Face.X)
            || !Vertices.IsValidIndex(Face.Y)
            || !Vertices.IsValidIndex(Face.Z)
            || Face.X == Face.Y
            || Face.Y == Face.Z
            || Face.X == Face.Z)
        {
            ++RejectedTriangles;
            continue;
        }

        // Camera->UE basis has determinant -1. Reverse winding once.
        const int32 TriangleId = Mesh.AppendTriangle(
            VertexIds[Face.X],
            VertexIds[Face.Z],
            VertexIds[Face.Y]
        );

        if (TriangleId < 0)
        {
            ++RejectedTriangles;
            continue;
        }

        ++AcceptedTriangles;
    }

    if (AcceptedTriangles == 0)
    {
        OutError = TEXT(
            "Appearance surface contains no renderable triangles"
        );
        return false;
    }

    Mesh.EnableAttributes();
    Mesh.Attributes()->EnablePrimaryColors();

    FDynamicMeshUVOverlay* UVOverlay = Mesh.Attributes()->PrimaryUV();
    FDynamicMeshColorOverlay* ColorOverlay =
        Mesh.Attributes()->PrimaryColors();

    if (!UVOverlay || !ColorOverlay)
    {
        OutError = TEXT(
            "Could not initialize DynamicMesh UV/color overlays"
        );
        return false;
    }

    UVOverlay->CreatePerVertex(0.0f, true);
    ColorOverlay->CreatePerVertex(0.0f, true);

    for (int32 Index = 0; Index < Vertices.Num(); ++Index)
    {
        const FVector2f UV = bHasUVs
            ? UVs[Index]
            : FVector2f::ZeroVector;

        UVOverlay->SetElement(VertexIds[Index], UV);

        const FColor Pixel = bHasSourceImage
            ? SampleSourceColorNearest(SourceImage, UV)
            : FColor::White;

        ColorOverlay->SetElement(
            VertexIds[Index],
            FVector4f(
                float(Pixel.R) / 255.0f,
                float(Pixel.G) / 255.0f,
                float(Pixel.B) / 255.0f,
                float(Pixel.A) / 255.0f
            )
        );
    }

    FMeshNormals::InitializeOverlayToPerVertexNormals(
        Mesh.Attributes()->PrimaryNormals(),
        false
    );

    if (!Mesh.CheckValidity(
        FDynamicMesh3::FValidityOptions(),
        EValidityCheckFailMode::ReturnOnly
    ))
    {
        OutError = TEXT(
            "DynamicMesh validity check failed for Appearance surface"
        );
        return false;
    }

    MeshComponent->SetMesh(MoveTemp(Mesh));
    MeshComponent->SetVisibility(true);

    if (RejectedTriangles > 0)
    {
        const FString Message = FString::Printf(
            TEXT(
                "%d invalid/non-manifold Appearance triangles were skipped."
            ),
            RejectedTriangles
        );
        LastWarning = LastWarning.IsEmpty()
            ? Message
            : LastWarning + TEXT(" ") + Message;
    }

    return true;
}

bool AHumanAssetAppearanceActor::LoadNativeSplat(
    FString& OutError
)
{
    OutError.Reset();

    const FString PlyPath = RuntimeAsset.GetNativeGeometryPath();
    if (PlyPath.IsEmpty() || !FPaths::FileExists(PlyPath))
    {
        OutError = FString::Printf(
            TEXT("Native ml-sharp PLY is missing: %s"),
            *PlyPath
        );
        return false;
    }

    SplatRenderer = MakeUnique<FGuwinstonRenderer>(GetWorld());

    FSplatLoadRequest Request;
    Request.AbsolutePath = FPaths::ConvertRelativePathToFull(PlyPath);

    // Guwinston already imports 3DGS meters as UE centimeters and maps
    // source/OpenCV axes to UE. Only the Scale Lock multiplier remains.
    Request.UniformSourceScale = RuntimeAsset.GetGlobalScaleFactor();
    Request.Placement = GetActorTransform();

    if (!SplatRenderer->BeginLoad(Request))
    {
        const FSplatRendererStatus RendererStatus =
            SplatRenderer->GetStatus();

        OutError = RendererStatus.Error.IsEmpty()
            ? TEXT("Native splat renderer rejected the PLY")
            : RendererStatus.Error;

        SplatRenderer->Shutdown();
        SplatRenderer.Reset();
        return false;
    }

    MeshComponent->SetVisibility(false);
    LastSplatPlacement = Request.Placement;
    return true;
}

void AHumanAssetAppearanceActor::SetFailed(
    const FString& Error
)
{
    LastError = Error;
    State = EHumanAssetAppearanceState::Failed;

    UE_LOG(
        LogTemp,
        Error,
        TEXT("HumanAsset Appearance failed: %s"),
        *LastError
    );
}

void AHumanAssetAppearanceActor::UpdateSplatPlacement()
{
    if (!SplatRenderer)
    {
        return;
    }

    const FTransform Current = GetActorTransform();
    if (!Current.Equals(LastSplatPlacement, 1.e-4f))
    {
        if (!SplatRenderer->SetPlacement(Current))
        {
            SetFailed(
                TEXT("Could not update native splat placement")
            );
            return;
        }

        LastSplatPlacement = Current;
    }
}

FSplatActiveAssetInfo AHumanAssetAppearanceActor::GetActiveAssetInfo() const
{
    FSplatActiveAssetInfo Info;
    Info.Path=LoadedAppearancePath;
    Info.GeometryEngine=GeometryEngine;
    Info.Warning=LastWarning;
    Info.Error=LastError;
    Info.SourceScale=RuntimeAsset.GetGlobalScaleFactor();
    Info.DisplayScale=GetActorScale3D();
    if (SplatRenderer)
    {
        const auto Status=SplatRenderer->GetStatus();
        Info.Representation=ESplatActiveRepresentation::AppearanceSplat;
        Info.Backend=SplatRenderer->GetBackendName().ToString();
        Info.State=Status.State;
        if (Info.Error.IsEmpty()) Info.Error=Status.Error;
        Info.SplatCount=Status.SplatCount;
        Info.CpuBytes=Status.CpuResidentBytes;
        Info.GpuBytes=Status.GpuResidentBytes;
    }
    else if (State==EHumanAssetAppearanceState::Ready && MeshComponent && MeshComponent->IsVisible())
    {
        Info.Representation=ESplatActiveRepresentation::ObservedMesh;
        Info.Backend=TEXT("DynamicMesh (vertex colours)");
        Info.State=ESplatLoadState::Ready; // mesh constructed; no native GPU qualification
    }
    else if (State==EHumanAssetAppearanceState::Failed) Info.State=ESplatLoadState::Failed;
    else if (State==EHumanAssetAppearanceState::Loading) Info.State=ESplatLoadState::Loading;
    if (State==EHumanAssetAppearanceState::Failed) Info.State=ESplatLoadState::Failed;
    return Info;
}
