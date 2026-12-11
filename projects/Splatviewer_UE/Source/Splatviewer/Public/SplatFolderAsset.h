#pragma once
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "SplatFolderAsset.generated.h"

// Discovery only. Sidecar presence is not a compatibility or readiness claim.
USTRUCT(BlueprintType)
struct SPLATVIEWER_API FSplatFolderAsset {
 GENERATED_BODY()
 UPROPERTY(BlueprintReadOnly) FString Directory;
 UPROPERTY(BlueprintReadOnly) TArray<FString> Frames;
 UPROPERTY(BlueprintReadOnly) double FPS=0.0; // 0 = unspecified
 UPROPERTY(BlueprintReadOnly) double SourceScale=1.0; // multiplier, not unit conversion
 UPROPERTY(BlueprintReadOnly) FString AppearanceCandidate;
 UPROPERTY(BlueprintReadOnly) FString PhysicsCandidate;
 UPROPERTY(BlueprintReadOnly) FString PreviewPath;
};

UCLASS()
class SPLATVIEWER_API USplatFolderAssetLibrary : public UBlueprintFunctionLibrary {
 GENERATED_BODY()
public:
 // Direct children only. Every PLY in an asset directory is a frame.
 UFUNCTION(BlueprintCallable, Category="Splatviewer|Library")
 static bool InspectAsset(const FString& Directory, FSplatFolderAsset& Asset, FString& Error);
 // Natural ASCII digit ordering, then original UTF-16 filename order.
 static bool NaturalLess(const FString& A,const FString& B);
};
