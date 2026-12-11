#pragma once
#include "CoreMinimal.h"

// Physics manifests use SHA-256, not the render-cache BLAKE3 key.
// Fail closed on unsupported platforms or I/O/provider failure.
bool SplatSourceSha256(const FString& Path,int64 ExpectedSize,FString& Out);
