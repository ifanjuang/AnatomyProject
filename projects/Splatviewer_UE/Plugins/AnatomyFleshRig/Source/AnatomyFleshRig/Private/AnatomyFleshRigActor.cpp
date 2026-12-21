#include "AnatomyFleshRigActor.h"

#include "Animation/AnimSequence.h"
#include "ChaosFlesh/ChaosDeformableCollisionsComponent.h"
#include "ChaosFlesh/ChaosDeformableSolverComponent.h"
#include "ChaosFlesh/FleshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Modules/ModuleManager.h"
#include "PhysicsEngine/BodySetup.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, AnatomyFleshRig)
DEFINE_LOG_CATEGORY_STATIC(LogAnatomyFleshRig, Log, All);

AAnatomyFleshRigActor::AAnatomyFleshRigActor()
{
    Tissue = CreateDefaultSubobject<UFleshComponent>(TEXT("Tissue"));
    SetRootComponent(Tissue);

    PoseDriver = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("PoseDriver"));
    PoseDriver->SetupAttachment(Tissue);
    PoseDriver->SetHiddenInGame(true);
    PoseDriver->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    PoseDriver->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
    PoseDriver->bEnableUpdateRateOptimizations = false;

    Solver = CreateDefaultSubobject<UDeformableSolverComponent>(TEXT("Solver"));
    Solver->SetupAttachment(Tissue);
    Solver->SolverTiming.ExecutionModel = Chaos_Deformable_PostPhysics;
    Solver->SolverTiming.bDoThreadedAdvance = false;
    Solver->SolverCollisions.bUseFloor = false;

    Collisions = CreateDefaultSubobject<UDeformableCollisionsComponent>(TEXT("FleshCollisions"));
    Collisions->SetupAttachment(Tissue);
    ContactProbe = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ContactProbe"));
    ContactProbe->SetupAttachment(Tissue);
    ContactProbe->SetMobility(EComponentMobility::Movable);
    ContactProbe->SetCollisionEnabled(ECollisionEnabled::NoCollision);
}

void AAnatomyFleshRigActor::BeginPlay()
{
    Super::BeginPlay();
    if (!Tissue->GetRestCollection() || Tissue->GetDeformableSolver() || Collisions->GetDeformableSolver()
        || Solver->SolverEvolution.SolverQuasistatics.bDoQuasistatics)
    {
        UE_LOG(LogAnatomyFleshRig, Error, TEXT("%s needs a Flesh Asset and its own dynamic solver."), *GetName());
        return;
    }

    const USkeletalMesh* DriverMesh = PoseDriver->GetSkeletalMeshAsset();
    if (DriverMesh || PoseClip || bPlayPoseClip)
    {
        if (!DriverMesh || !PoseClip || !DriverMesh->GetSkeleton()
            || DriverMesh->GetSkeleton() != PoseClip->GetSkeleton()
            || !Tissue->IsSkeletalMeshAnimationCompatible(PoseDriver)
            || !FMath::IsFinite(PoseStartSeconds) || PoseStartSeconds < 0.f
            || PoseStartSeconds > PoseClip->GetPlayLength())
        {
            UE_LOG(LogAnatomyFleshRig, Error,
                   TEXT("%s needs a clip on the exact driver skeleton, matching Flesh bone bindings, and a valid start time."),
                   *GetName());
            return;
        }
    }

    const UStaticMesh* ProbeMesh = ContactProbe->GetStaticMesh();
    if (ProbeMesh)
    {
        const UBodySetup* Body = ProbeMesh->GetBodySetup();
        if (!Body || (Body->AggGeom.SphereElems.IsEmpty() && Body->AggGeom.BoxElems.IsEmpty()
            && Body->AggGeom.ConvexElems.IsEmpty()) || ContactProbe->GetMobility() != EComponentMobility::Movable)
        {
            UE_LOG(LogAnatomyFleshRig, Error, TEXT("%s needs a movable probe with simple sphere, box or convex collision."),
                   *GetName());
            return;
        }
    }

    if (PoseClip)
    {
        PoseDriver->PlayAnimation(PoseClip, bPlayPoseClip && bLoopPoseClip);
        PoseDriver->SetPosition(PoseStartSeconds, false);
        if (!bPlayPoseClip)
        {
            PoseDriver->Stop();
        }
        PoseDriver->RefreshBoneTransforms();
        Solver->AddTickPrerequisiteComponent(PoseDriver);
    }

    Tissue->EnableSimulation(Solver);
    if (ProbeMesh)
    {
        Collisions->AddStaticMeshComponent(ContactProbe);
        Collisions->EnableSimulation(Solver);
        bContactRegistered = true;
    }
}

bool AAnatomyFleshRigActor::MoveContactProbe(FVector WorldLocation)
{
    if (!bContactRegistered || WorldLocation.ContainsNaN())
    {
        return false;
    }
    ContactProbe->SetWorldLocation(WorldLocation);
    return true;
}
