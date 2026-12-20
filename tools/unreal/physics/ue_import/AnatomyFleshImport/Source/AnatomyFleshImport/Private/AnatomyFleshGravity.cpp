#include "AnatomyFleshGravity.h"

#include "ChaosFlesh/ChaosDeformableSolverActor.h"
#include "ChaosFlesh/ChaosDeformableSolverComponent.h"
#include "ChaosFlesh/FleshActor.h"
#include "ChaosFlesh/FleshAsset.h"
#include "ChaosFlesh/FleshComponent.h"
#include "ChaosFlesh/FleshDynamicAsset.h"
#include "CoreGlobals.h"
#include "Dom/JsonObject.h"
#include "Engine/Engine.h"
#include "Engine/EngineBaseTypes.h"
#include "Engine/World.h"
#include "GameFramework/WorldSettings.h"
#include "GeometryCollection/ManagedArray.h"
#include "Misc/FileHelper.h"
#include "Misc/ScopeExit.h"

namespace AnatomyFlesh
{
bool RunGravitySmoke(const UFleshAsset& Asset, const FFixture& Fixture, bool bGravity,
                     const FString& TracePath, FJsonObject& Report)
{
    constexpr int32 Steps = 180;
    constexpr float DeltaTime = 1.f / 300.f;
    constexpr double WorldGravityZ = -981.;
    constexpr double NoiseToleranceCm = .001;
    Report.SetBoolField(TEXT("gravity_enabled"), bGravity);
    Report.SetBoolField(TEXT("passed"), false);
    Report.SetNumberField(TEXT("completed_steps"), 0);

    const auto Fail = [&Report](const TCHAR* Reason)
    {
        Report.SetStringField(TEXT("failure"), Reason);
        UE_LOG(LogTemp, Error, TEXT("Gravity smoke: %s"), Reason);
        return false;
    };

    if (!GEngine)
    {
        return Fail(TEXT("The commandlet has no editor engine"));
    }
    UWorld* World = UWorld::CreateWorld(EWorldType::Game, false, FName(TEXT("AnatomyFleshGravityWorld")),
                                        GetTransientPackage(), true, ERHIFeatureLevel::Num, nullptr, false);
    if (!World)
    {
        return Fail(TEXT("Could not create the isolated gravity world"));
    }
    GEngine->CreateNewWorldContext(EWorldType::Game).SetCurrentWorld(World);
    ON_SCOPE_EXIT
    {
        World->DestroyWorld(false, nullptr);
        GEngine->DestroyWorldContext(World);
    };

    AWorldSettings* WorldSettings = World->GetWorldSettings(false, false);
    if (!WorldSettings)
    {
        return Fail(TEXT("The isolated gravity world has no world settings"));
    }
    WorldSettings->bGlobalGravitySet = true;
    WorldSettings->GlobalGravityZ = WorldGravityZ;
    AFleshActor* BodyActor = World->SpawnActor<AFleshActor>(FVector::ZeroVector, FRotator::ZeroRotator);
    ADeformableSolverActor* SolverActor = World->SpawnActor<ADeformableSolverActor>(FVector::ZeroVector, FRotator::ZeroRotator);
    UFleshComponent* Body = BodyActor ? BodyActor->GetFleshComponent() : nullptr;
    UDeformableSolverComponent* Solver = SolverActor ? SolverActor->GetDeformableSolverComponent() : nullptr;
    if (!Body || !Solver)
    {
        return Fail(TEXT("Could not create the Flesh component and its solver"));
    }
    Solver->SolverForces.bEnableGravity = bGravity;
    Solver->SolverCollisions.bUseFloor = false;
    Solver->SolverTiming.bDoThreadedAdvance = false;
    Solver->SolverTiming.FixTimeStep = true;
    Solver->SolverTiming.NumSubSteps = 1;
    Solver->SolverTiming.TimeStepSize = DeltaTime;
    Solver->SolverTiming.ExecutionModel = Chaos_Deformable_PostPhysics;
    Body->BodyForces.bApplyGravity = bGravity;
    Body->SetRestCollection(&Asset);
    Body->EnableSimulationFromActor(SolverActor);
    World->InitializeActorsForPlay(FURL(), true, nullptr);
    World->BeginPlay();
    if (!World->HasBegunPlay())
    {
        WorldSettings->NotifyBeginPlay();
    }
    if (!World->HasBegunPlay())
    {
        return Fail(TEXT("The isolated gravity world did not begin play"));
    }
    Solver->SetSimulationTicking(true);

    auto Access = Solver->GameThreadAccess();
    if (!Access())
    {
        return Fail(TEXT("Solver game-thread access was unavailable after BeginPlay"));
    }
    int32 Frame = Access.GetFrame();
    Report.SetNumberField(TEXT("initial_solver_frame"), Frame);
    const FVector Origin{FVector3f(Fixture.Vertices[Fixture.Marker])};
    FVector Marker = Origin;
    double PeakAnchor = 0.;
    double PeakMotion = 0.;
    double MinVolumeRatio = 1.;
    TArray<double> RestVolumes;
    for (const FIntVector4& Tet : Fixture.Tets)
    {
        RestVolumes.Add(SignedVolumeTimesSix(FVector(FVector3f(Fixture.Vertices[Tet.X])),
                                             FVector(FVector3f(Fixture.Vertices[Tet.Y])),
                                             FVector(FVector3f(Fixture.Vertices[Tet.Z])),
                                             FVector(FVector3f(Fixture.Vertices[Tet.W]))));
    }
    FString Trace = TEXT("time_s,solver_frame,x_cm,y_cm,z_cm,max_fixed_drift_cm,max_displacement_cm,min_volume_ratio\n");
    Trace += FString::Printf(TEXT("0,%d,%.9f,%.9f,%.9f,0,0,1\n"), Frame, Origin.X, Origin.Y, Origin.Z);
    for (int32 Step = 1; Step <= Steps; ++Step)
    {
        // The commandlet owns the world tick rather than the regular engine loop.
        ++GFrameCounter;
        World->Tick(LEVELTICK_All, DeltaTime);
        auto TickAccess = Solver->GameThreadAccess();
        if (!TickAccess() || TickAccess.GetFrame() != Frame + 1)
        {
            return Fail(TEXT("Expected one completed solver frame per world tick"));
        }
        Frame = TickAccess.GetFrame();
        const UFleshDynamicAsset* Dynamic = Body->GetDynamicCollection();
        const TManagedArray<FVector3f>* Positions = Dynamic ? Dynamic->FindPositions() : nullptr;
        if (!Positions || Positions->Num() != Fixture.Vertices.Num())
        {
            return Fail(TEXT("Flesh did not publish the expected dynamic positions"));
        }

        double Anchor = 0.;
        double Motion = 0.;
        for (int32 Index = 0; Index < Positions->Num(); ++Index)
        {
            if ((*Positions)[Index].ContainsNaN())
            {
                return Fail(TEXT("Flesh published a nonfinite position"));
            }
            const FVector Reference{FVector3f(Fixture.Vertices[Index])};
            const double Displacement = FVector::Dist(FVector((*Positions)[Index]), Reference);
            Motion = FMath::Max(Motion, Displacement);
        }
        for (const int32 Index : Fixture.Fixed)
        {
            const FVector Reference{FVector3f(Fixture.Vertices[Index])};
            Anchor = FMath::Max(Anchor, FVector::Dist(FVector((*Positions)[Index]), Reference));
        }
        double FrameMinVolumeRatio = TNumericLimits<double>::Max();
        for (int32 Index = 0; Index < Fixture.Tets.Num(); ++Index)
        {
            const FIntVector4& Tet = Fixture.Tets[Index];
            const double CurrentVolume = SignedVolumeTimesSix(FVector((*Positions)[Tet.X]), FVector((*Positions)[Tet.Y]),
                                                               FVector((*Positions)[Tet.Z]), FVector((*Positions)[Tet.W]));
            FrameMinVolumeRatio = FMath::Min(FrameMinVolumeRatio, CurrentVolume / RestVolumes[Index]);
        }
        PeakAnchor = FMath::Max(PeakAnchor, Anchor);
        PeakMotion = FMath::Max(PeakMotion, Motion);
        MinVolumeRatio = FMath::Min(MinVolumeRatio, FrameMinVolumeRatio);
        Marker = FVector((*Positions)[Fixture.Marker]);
        Trace += FString::Printf(TEXT("%.9f,%d,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f\n"),
                                 Step / 300., Frame, Marker.X, Marker.Y, Marker.Z, Anchor, Motion, FrameMinVolumeRatio);
        Report.SetNumberField(TEXT("completed_steps"), Step);
        if (FrameMinVolumeRatio <= 0.)
        {
            break;
        }
    }

    if (!FFileHelper::SaveStringToFile(Trace, *TracePath, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
    {
        return Fail(TEXT("Could not write the gravity trace"));
    }
    const double Drop = Origin.Z - Marker.Z;
    Report.SetNumberField(TEXT("world_gravity_z_cm_s2"), World->GetGravityZ());
    Report.SetNumberField(TEXT("fixed_step_s"), 1. / 300.);
    Report.SetNumberField(TEXT("solver_iterations"), Solver->SolverTiming.NumSolverIterations);
    Report.SetNumberField(TEXT("requested_steps"), Steps);
    Report.SetNumberField(TEXT("max_fixed_drift_cm"), PeakAnchor);
    Report.SetNumberField(TEXT("max_displacement_cm"), PeakMotion);
    Report.SetNumberField(TEXT("marker_drop_cm"), Drop);
    Report.SetNumberField(TEXT("min_volume_ratio"), MinVolumeRatio);
    Report.SetNumberField(TEXT("smoke_tolerance_cm"), NoiseToleranceCm);
    if (MinVolumeRatio <= 0. || PeakAnchor > NoiseToleranceCm || (bGravity ? Drop <= NoiseToleranceCm : PeakMotion > NoiseToleranceCm))
    {
        return Fail(TEXT("The volume orientation, fixed wall or gravity response failed the smoke check"));
    }
    Report.SetBoolField(TEXT("passed"), true);
    return true;
}
}
