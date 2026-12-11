#pragma once

#include "CoreMinimal.h"
#include "Containers/ArrayView.h"

/**
 * Metadata for one raw chunk inside a Human Asset (.sapp/.sphys) runtime container.
 *
 * The file format is intentionally simple: all data is uncompressed,
 * little-endian and C-order. The JSON manifest at the end of the file
 * records dtype, shape, byte offset and byte size for every chunk.
 */
enum class EHumanAssetRuntimeKind : uint8
{
    Unknown,
    Appearance,
    Physics
};

struct SPLATVIEWER_API FSapiensPhysicsRuntimeChunk
{
    FName Name;
    FString DType;
    TArray<int64> Shape;
    uint64 Offset = 0;
    uint64 NumBytes = 0;
    uint64 ElementCount = 0;
    int32 ElementSize = 0;
};

/**
 * Validated in-memory view of one Human Asset container. The transitional
 * class name is retained for source compatibility while it now accepts both
 * .sapp and .sphys containers.
 *
 * This class owns the whole file buffer so raw chunk pointers remain valid
 * for the lifetime of the instance.
 */
class SPLATVIEWER_API FSapiensPhysicsRuntimeAsset
{
public:
    bool LoadFromFile(const FString& FilePath, FString& OutError);
    void Reset();

    bool IsLoaded() const { return bLoaded; }
    const FString& GetFilePath() const { return LoadedFilePath; }
    const FString& GetManifestJson() const { return ManifestJson; }
    EHumanAssetRuntimeKind GetKind() const { return Kind; }
    const FString& GetSchema() const { return Schema; }
    const FString& GetSourceImagePath() const { return SourceImagePath; }
    const FString& GetSourceSha256() const { return SourceSha256; }
    const FString& GetGeometryEngine() const { return GeometryEngine; }
    const FString& GetNativeGeometryPath() const { return NativeGeometryPath; }
    const FString& GetScaleStatus() const { return ScaleStatus; }
    const FString& GetScaleHash() const { return ScaleHash; }
    double GetGlobalScaleFactor() const { return GlobalScaleFactor; }
    const TArray<FString>& GetJointNames() const { return JointNames; }

    const FSapiensPhysicsRuntimeChunk* FindChunk(FName Name) const;

    bool GetChunkData(
        FName Name,
        const uint8*& OutData,
        uint64& OutNumBytes
    ) const;

    bool CopyFloat3Chunk(
        FName Name,
        TArray<FVector3f>& OutValues,
        FString& OutError
    ) const;

    bool CopyFloat2Chunk(
        FName Name,
        TArray<FVector2f>& OutValues,
        FString& OutError
    ) const;

    bool CopyInt3Chunk(
        FName Name,
        TArray<FIntVector>& OutValues,
        FString& OutError
    ) const;

    bool CopyFloatChunk(
        FName Name,
        TArray<float>& OutValues,
        FString& OutError
    ) const;

    bool CopyInt32Chunk(
        FName Name,
        TArray<int32>& OutValues,
        FString& OutError
    ) const;

    bool CopyUInt8Chunk(
        FName Name,
        TArray<uint8>& OutValues,
        FString& OutError
    ) const;

private:
    bool ValidateAndIndexManifest(
        uint64 DataOffset,
        uint64 ManifestOffset,
        const TSharedPtr<class FJsonObject>& Root,
        FString& OutError
    );

    static int32 DTypeElementSize(const FString& DType);

    template <typename T>
    bool CopyFlatChunkChecked(
        FName Name,
        const TCHAR* ExpectedDType,
        int32 ExpectedTrailingDimension,
        TArray<T>& OutValues,
        FString& OutError
    ) const
    {
        const FSapiensPhysicsRuntimeChunk* Chunk = FindChunk(Name);
        if (!Chunk)
        {
            OutError = FString::Printf(TEXT("Missing .sphys chunk: %s"), *Name.ToString());
            return false;
        }

        if (Chunk->DType != ExpectedDType)
        {
            OutError = FString::Printf(
                TEXT("Chunk %s has dtype %s; expected %s"),
                *Name.ToString(),
                *Chunk->DType,
                ExpectedDType
            );
            return false;
        }

        if (ExpectedTrailingDimension > 0)
        {
            if (Chunk->Shape.Num() != 2 || Chunk->Shape[1] != ExpectedTrailingDimension)
            {
                OutError = FString::Printf(
                    TEXT("Chunk %s has unexpected shape"),
                    *Name.ToString()
                );
                return false;
            }
        }
        else if (Chunk->Shape.Num() != 1)
        {
            OutError = FString::Printf(
                TEXT("Chunk %s must be a flat 1D array"),
                *Name.ToString()
            );
            return false;
        }

        if (Chunk->ElementSize <= 0 || Chunk->NumBytes % sizeof(T) != 0)
        {
            OutError = FString::Printf(
                TEXT("Chunk %s byte size is incompatible with destination type"),
                *Name.ToString()
            );
            return false;
        }

        const uint8* Data = nullptr;
        uint64 NumBytes = 0;
        if (!GetChunkData(Name, Data, NumBytes))
        {
            OutError = FString::Printf(
                TEXT("Could not access .sphys chunk: %s"),
                *Name.ToString()
            );
            return false;
        }

        const uint64 Count64 = NumBytes / sizeof(T);
        if (Count64 > static_cast<uint64>(MAX_int32))
        {
            OutError = FString::Printf(
                TEXT("Chunk %s is too large for a UE TArray"),
                *Name.ToString()
            );
            return false;
        }

        OutValues.SetNumUninitialized(static_cast<int32>(Count64));
        if (NumBytes > 0)
        {
            FMemory::Memcpy(OutValues.GetData(), Data, static_cast<SIZE_T>(NumBytes));
        }
        return true;
    }

    bool bLoaded = false;
    FString LoadedFilePath;
    FString ManifestJson;
    EHumanAssetRuntimeKind Kind = EHumanAssetRuntimeKind::Unknown;
    FString Schema;
    FString SourceImagePath;
    FString SourceSha256;
    FString GeometryEngine;
    FString NativeGeometryPath;
    FString ScaleStatus;
    FString ScaleHash;
    double GlobalScaleFactor = 1.0;

    TArray<uint8> Storage;
    TMap<FName, FSapiensPhysicsRuntimeChunk> Chunks;
    TArray<FString> JointNames;
};
