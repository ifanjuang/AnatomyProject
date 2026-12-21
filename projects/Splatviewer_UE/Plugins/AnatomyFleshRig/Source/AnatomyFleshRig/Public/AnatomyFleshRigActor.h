#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "AnatomyFleshRigActor.generated.h"

class UAnimSequence;
class UDeformableCollisionsComponent;
class UDeformableSolverComponent;
class UFleshComponent;
class USkeletalMeshComponent;
class UStaticMeshComponent;

UCLASS(Blueprintable)
class ANATOMYFLESHRIG_API AAnatomyFleshRigActor : public AActor
{
    GENERATED_BODY()

public:
    AAnatomyFleshRigActor();

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Flesh")
    TObjectPtr<UFleshComponent> Tissue;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Flesh")
    TObjectPtr<UDeformableSolverComponent> Solver;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Flesh|Pose")
    TObjectPtr<USkeletalMeshComponent> PoseDriver;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Flesh|Pose", meta = (ExposeOnSpawn = "true"))
    TObjectPtr<UAnimSequence> PoseClip;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Flesh|Pose", meta = (ExposeOnSpawn = "true"))
    bool bPlayPoseClip = false;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Flesh|Pose", meta = (ClampMin = "0.0", ExposeOnSpawn = "true"))
    float PoseStartSeconds = 0.f;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Flesh|Pose", meta = (EditCondition = "bPlayPoseClip"))
    bool bLoopPoseClip = false;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Flesh|Contact")
    TObjectPtr<UStaticMeshComponent> ContactProbe;

    UFUNCTION(BlueprintCallable, Category = "Flesh|Contact")
    bool MoveContactProbe(FVector WorldLocation);

protected:
    virtual void BeginPlay() override;

private:
    UPROPERTY()
    TObjectPtr<UDeformableCollisionsComponent> Collisions;

    bool bContactRegistered = false;
};
