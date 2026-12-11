#pragma once

#include "CoreMinimal.h"
#include "Containers/ArrayView.h"

class FSapiensPhysicsRuntimeAsset;

// OpenCV camera axes, meters. This is a correspondence transform,
// not actor placement or a second visual scale.
struct SPLATVIEWER_API FGaussianBindingSimilarity
{
    double Scale = 1.0;
    FVector3d Rows[3] = {FVector3d(1,0,0), FVector3d(0,1,0), FVector3d(0,0,1)};
    FVector3d Translation = FVector3d::ZeroVector;

    bool IsValid() const;
    FVector3d ToLocked(const FVector3d& P) const;
    FVector3d ToSource(const FVector3d& P) const;
};

// CPU diagnostic bridge. Never reports GPU readiness. Caller must supply
// the actual verified source-file SHA256, not a copied manifest assertion.
class SPLATVIEWER_API FGaussianSurfaceBindings
{
public:
    bool Load(const FSapiensPhysicsRuntimeAsset& Asset,
              const FString& VerifiedSourceSha256, int32 ExpectedCount, FString& OutError);
    void Reset();
    bool IsLoaded() const { return Owners.Num() > 0; }
    int32 Num() const { return Owners.Num(); }
    int32 GetBoundCount() const { return BoundCount; }
    const FGaussianBindingSimilarity& GetSimilarity() const { return Similarity; }

    // Packed index -> original PLY vertex index. Must be obtained from the
    // exact renderer import, not reconstructed from quantized coordinates.
    bool BuildRendererOrder(TConstArrayView<int32> PackedToSource,
                            TArray<int32>& OutOwners, FString& OutError) const;
    static bool RemapOwners(TConstArrayView<int32> SourceOwners,
                            TConstArrayView<int32> PackedToSource,
                            TArray<int32>& OutOwners, FString& OutError);

private:
    TArray<int32> Owners;
    FGaussianBindingSimilarity Similarity;
    int32 BoundCount = 0;
};
