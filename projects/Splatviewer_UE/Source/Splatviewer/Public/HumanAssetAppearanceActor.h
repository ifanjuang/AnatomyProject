#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "SapiensAppearanceRuntimeAsset.h"
#include "SplatActiveAssetInfo.h"
#include "HumanAssetAppearanceActor.generated.h"

class UDynamicMeshComponent;
class USceneComponent;
class FGuwinstonRenderer;

UENUM(BlueprintType)
enum class EHumanAssetAppearanceState : uint8
{
    Idle,
    Loading,
    Ready,
    Submitted,
    Failed
};

/**
 * Runtime viewer for one Human Asset Appearance container (.sapp).
 *
 * Sapiens:
 *   observed surface -> DynamicMesh -> source-image sampled vertex colors.
 *
 * ml-sharp:
 *   native PLY -> configured splat backend. The backend owns its native
 *   source-unit/axis import; the .sapp Scale Lock is applied once as a
 *   post-import uniform multiplier.
 */
UCLASS(BlueprintType)
class SPLATVIEWER_API AHumanAssetAppearanceActor : public AActor
{
    GENERATED_BODY()

public:
    AHumanAssetAppearanceActor();
    virtual ~AHumanAssetAppearanceActor() override;

    virtual void Tick(float DeltaSeconds) override;
    virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

    UFUNCTION(BlueprintCallable, Category="Human Asset|Appearance")
    bool LoadAppearanceAsset(const FString& FilePath);

    UFUNCTION(BlueprintCallable, Category="Human Asset|Appearance")
    void UnloadAppearance();

    UFUNCTION(BlueprintPure, Category="Human Asset|Appearance")
    EHumanAssetAppearanceState GetAppearanceState() const { return State; }

    UFUNCTION(BlueprintPure, Category="Human Asset|Appearance")
    FString GetGeometryEngine() const { return GeometryEngine; }

    UFUNCTION(BlueprintPure, Category="Human Asset|Appearance")
    FString GetLoadedAppearancePath() const { return LoadedAppearancePath; }

    UFUNCTION(BlueprintPure, Category="Human Asset|Appearance")
    FString GetLastError() const { return LastError; }

    UFUNCTION(BlueprintPure, Category="Human Asset|Appearance")
    FString GetLastWarning() const { return LastWarning; }

    UFUNCTION(BlueprintPure, Category="Human Asset|Appearance")
    int64 GetLoadGeneration() const { return static_cast<int64>(LoadGeneration); }

    FSplatActiveAssetInfo GetActiveAssetInfo() const;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Human Asset|Appearance")
    TObjectPtr<USceneComponent> SceneRoot;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Human Asset|Appearance")
    TObjectPtr<UDynamicMeshComponent> MeshComponent;

private:
    bool BuildObservedSurfacePreview(FString& OutError);
    bool LoadNativeSplat(FString& OutError);
    bool HasObservedSurface() const;
    void SetFailed(const FString& Error);
    void UpdateSplatPlacement();

    FSapiensAppearanceRuntimeAsset RuntimeAsset;
    TUniquePtr<FGuwinstonRenderer> SplatRenderer;

    EHumanAssetAppearanceState State = EHumanAssetAppearanceState::Idle;
    FString GeometryEngine;
    FString LoadedAppearancePath;
    FString LastError;
    FString LastWarning;
    uint64 LoadGeneration = 0;
    FTransform LastSplatPlacement = FTransform::Identity;
};
