#pragma once

#include "CoreMinimal.h"

class FJsonObject;
class UFleshAsset;

namespace AnatomyFlesh
{
struct FFixture
{
    FString SourceCaseSha;
    TArray<FVector> Vertices;
    TArray<FIntVector4> Tets;
    TArray<int32> Fixed;
    int32 Marker = INDEX_NONE;
};

inline double SignedVolumeTimesSix(const FVector& A, const FVector& B, const FVector& C, const FVector& D)
{
    return FVector::DotProduct(B-A, FVector::CrossProduct(C-A, D-A));
}

bool RunGravitySmoke(const UFleshAsset& Asset, const FFixture& Fixture, bool bGravity,
                     const FString& TracePath, FJsonObject& Report);
}
