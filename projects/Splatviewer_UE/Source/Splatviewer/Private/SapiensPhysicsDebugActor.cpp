#include "SapiensPhysicsDebugActor.h"

#include "DrawDebugHelpers.h"
#include "Misc/Paths.h"

ASapiensPhysicsDebugActor::ASapiensPhysicsDebugActor()
{
    PrimaryActorTick.bCanEverTick = true;
    PrimaryActorTick.TickGroup = TG_PostUpdateWork;
}

void ASapiensPhysicsDebugActor::BeginPlay()
{
    Super::BeginPlay();

    if (bLoadOnBeginPlay && !RuntimeAssetPath.IsEmpty())
    {
        LoadRuntimeAsset();
    }
}

void ASapiensPhysicsDebugActor::Tick(float DeltaSeconds)
{
    Super::Tick(DeltaSeconds);
    (void)DeltaSeconds;

    if (RuntimeAsset.IsLoaded())
    {
        DrawDebugAsset();
    }
}

bool ASapiensPhysicsDebugActor::LoadRuntimeAsset()
{
    LastLoadError.Reset();

    if (RuntimeAssetPath.IsEmpty())
    {
        LastLoadError = TEXT("RuntimeAssetPath is empty");
        return false;
    }

    const FString AbsolutePath = FPaths::ConvertRelativePathToFull(RuntimeAssetPath);
    if (!RuntimeAsset.LoadFromFile(AbsolutePath, LastLoadError))
    {
        UnloadRuntimeAsset();
        return false;
    }

    FString Error;

    if (!RuntimeAsset.CopyFloat3Chunk(
        TEXT("physics.body_surface"),
        BodySurface,
        Error
    ))
    {
        LastLoadError = Error;
        UnloadRuntimeAsset();
        return false;
    }

    // Core points are useful for validating layer direction but are not required
    // for the debug actor to load.
    RuntimeAsset.CopyFloat3Chunk(
        TEXT("physics.body_core"),
        BodyCore,
        Error
    );

    if (!RuntimeAsset.CopyFloat3Chunk(
        TEXT("physics.joint_positions"),
        JointPositions,
        Error
    ))
    {
        LastLoadError = Error;
        UnloadRuntimeAsset();
        return false;
    }

    if (!RuntimeAsset.CopyInt32Chunk(
        TEXT("physics.joint_physics_parent"),
        JointPhysicsParent,
        Error
    ))
    {
        LastLoadError = Error;
        UnloadRuntimeAsset();
        return false;
    }

    if (!RuntimeAsset.CopyUInt8Chunk(
        TEXT("physics.joint_structural_mask"),
        JointStructuralMask,
        Error
    ))
    {
        LastLoadError = Error;
        UnloadRuntimeAsset();
        return false;
    }

    if (!RuntimeAsset.CopyFloat3Chunk(
        TEXT("physics.observed_position"),
        ObservedPositions,
        Error
    ))
    {
        LastLoadError = Error;
        UnloadRuntimeAsset();
        return false;
    }

    if (!RuntimeAsset.CopyUInt8Chunk(
        TEXT("physics.observed_kind"),
        ObservedKinds,
        Error
    ))
    {
        LastLoadError = Error;
        UnloadRuntimeAsset();
        return false;
    }

    if (JointPhysicsParent.Num() != JointPositions.Num()
        || JointStructuralMask.Num() != JointPositions.Num())
    {
        LastLoadError = TEXT("Joint arrays have inconsistent lengths");
        UnloadRuntimeAsset();
        return false;
    }

    if (ObservedKinds.Num() != ObservedPositions.Num())
    {
        LastLoadError = TEXT("Observed controller arrays have inconsistent lengths");
        UnloadRuntimeAsset();
        return false;
    }

    RuntimeAssetPath = AbsolutePath;
    return true;
}

void ASapiensPhysicsDebugActor::UnloadRuntimeAsset()
{
    RuntimeAsset.Reset();
    BodySurface.Reset();
    BodyCore.Reset();
    JointPositions.Reset();
    JointPhysicsParent.Reset();
    JointStructuralMask.Reset();
    ObservedPositions.Reset();
    ObservedKinds.Reset();
}

FVector ASapiensPhysicsDebugActor::ToUnrealWorld(
    const FVector3f& SapiensCameraMeters
) const
{
    // Sapiens/OpenCV camera:
    //   +X right, +Y down, +Z forward, meters.
    //
    // Unreal:
    //   +X forward, +Y right, +Z up, centimeters.
    //
    // The sign flip on camera Y also performs the required handedness change.
    const FVector LocalCentimeters(
        static_cast<double>(SapiensCameraMeters.Z) * 100.0,
        static_cast<double>(SapiensCameraMeters.X) * 100.0,
        static_cast<double>(-SapiensCameraMeters.Y) * 100.0
    );
    return GetActorTransform().TransformPosition(LocalCentimeters);
}

void ASapiensPhysicsDebugActor::DrawDebugAsset()
{
    UWorld* World = GetWorld();
    if (!World)
    {
        return;
    }

    if (bDrawSkeleton)
    {
        const int32 Count = JointPositions.Num();
        for (int32 Joint = 0; Joint < Count; ++Joint)
        {
            if (!JointStructuralMask.IsValidIndex(Joint)
                || JointStructuralMask[Joint] == 0)
            {
                continue;
            }

            const FVector JointWorld = ToUnrealWorld(JointPositions[Joint]);
            DrawDebugPoint(
                World,
                JointWorld,
                JointPointSize,
                FColor::Cyan,
                false,
                0.0f
            );

            if (!JointPhysicsParent.IsValidIndex(Joint))
            {
                continue;
            }

            const int32 Parent = JointPhysicsParent[Joint];
            if (Parent < 0
                || !JointPositions.IsValidIndex(Parent)
                || !JointStructuralMask.IsValidIndex(Parent)
                || JointStructuralMask[Parent] == 0)
            {
                continue;
            }

            DrawDebugLine(
                World,
                ToUnrealWorld(JointPositions[Parent]),
                JointWorld,
                FColor::Cyan,
                false,
                0.0f,
                0,
                1.5f
            );
        }
    }

    if (bDrawBodySurface)
    {
        const int32 Stride = FMath::Max(1, BodyPointStride);
        for (int32 Index = 0; Index < BodySurface.Num(); Index += Stride)
        {
            DrawDebugPoint(
                World,
                ToUnrealWorld(BodySurface[Index]),
                BodyPointSize,
                FColor(80, 160, 255),
                false,
                0.0f
            );
        }
    }

    if (bDrawBodyCore && BodyCore.Num() == BodySurface.Num())
    {
        const int32 Stride = FMath::Max(1, BodyPointStride);
        for (int32 Index = 0; Index < BodyCore.Num(); Index += Stride)
        {
            DrawDebugPoint(
                World,
                ToUnrealWorld(BodyCore[Index]),
                BodyPointSize,
                FColor(180, 90, 255),
                false,
                0.0f
            );
        }
    }

    if (bDrawObservedControllers)
    {
        const int32 Stride = FMath::Max(1, ObservedPointStride);
        for (int32 Index = 0; Index < ObservedPositions.Num(); Index += Stride)
        {
            FColor Color = FColor::White;
            if (ObservedKinds.IsValidIndex(Index))
            {
                switch (ObservedKinds[Index])
                {
                case 0:
                    Color = FColor::Green; // visible body
                    break;
                case 1:
                    Color = FColor::Orange; // clothing/hair/shoe shell
                    break;
                default:
                    Color = FColor::White;
                    break;
                }
            }

            DrawDebugPoint(
                World,
                ToUnrealWorld(ObservedPositions[Index]),
                ControllerPointSize,
                Color,
                false,
                0.0f
            );
        }
    }
}
