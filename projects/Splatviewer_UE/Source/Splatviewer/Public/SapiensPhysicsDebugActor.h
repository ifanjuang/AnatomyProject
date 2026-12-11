#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "SapiensPhysicsRuntimeAsset.h"
#include "SapiensPhysicsDebugActor.generated.h"

UCLASS()
class SPLATVIEWER_API ASapiensPhysicsDebugActor : public AActor
{
    GENERATED_BODY()

public:
    ASapiensPhysicsDebugActor();

    virtual void BeginPlay() override;
    virtual void Tick(float DeltaSeconds) override;

    UFUNCTION(BlueprintCallable, Category="Sapiens Physics|Debug")
    bool LoadRuntimeAsset();

    UFUNCTION(BlueprintCallable, Category="Sapiens Physics|Debug")
    void UnloadRuntimeAsset();

    UFUNCTION(BlueprintPure, Category="Sapiens Physics|Debug")
    bool IsRuntimeAssetLoaded() const { return RuntimeAsset.IsLoaded(); }

    UFUNCTION(BlueprintPure, Category="Sapiens Physics|Debug")
    FString GetLastLoadError() const { return LastLoadError; }

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics|Debug")
    FString RuntimeAssetPath;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics|Debug")
    bool bLoadOnBeginPlay = true;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics|Debug")
    bool bDrawSkeleton = true;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics|Debug")
    bool bDrawBodySurface = true;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics|Debug")
    bool bDrawBodyCore = false;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics|Debug")
    bool bDrawObservedControllers = true;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics|Debug", meta=(ClampMin="1"))
    int32 BodyPointStride = 20;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics|Debug", meta=(ClampMin="1"))
    int32 ObservedPointStride = 1;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics|Debug", meta=(ClampMin="0.1"))
    float BodyPointSize = 2.0f;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics|Debug", meta=(ClampMin="0.1"))
    float JointPointSize = 6.0f;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Sapiens Physics|Debug", meta=(ClampMin="0.1"))
    float ControllerPointSize = 3.0f;

private:
    FVector ToUnrealWorld(const FVector3f& SapiensCameraMeters) const;
    void DrawDebugAsset();

    FSapiensPhysicsRuntimeAsset RuntimeAsset;
    FString LastLoadError;

    TArray<FVector3f> BodySurface;
    TArray<FVector3f> BodyCore;
    TArray<FVector3f> JointPositions;
    TArray<int32> JointPhysicsParent;
    TArray<uint8> JointStructuralMask;

    TArray<FVector3f> ObservedPositions;
    TArray<uint8> ObservedKinds;
};
