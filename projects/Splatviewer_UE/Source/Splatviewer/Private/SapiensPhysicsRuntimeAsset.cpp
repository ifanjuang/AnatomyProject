#include "SapiensPhysicsRuntimeAsset.h"

#include "Containers/StringConv.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "HAL/Platform.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace
{
constexpr uint32 ExpectedVersion = 1;
constexpr uint32 ExpectedEndianMarker = 0x01020304u;
constexpr uint64 ExpectedHeaderSize = 64;
constexpr uint64 ExpectedChunkAlignment = 64;

#pragma pack(push, 1)
struct FSphysicsFileHeader
{
    ANSICHAR Magic[8];
    uint32 Version;
    uint32 EndianMarker;
    uint64 FileSize;
    uint64 ManifestOffset;
    uint64 ManifestSize;
    uint64 DataOffset;
    uint8 Reserved[16];
};
#pragma pack(pop)

static_assert(sizeof(FSphysicsFileHeader) == 64, "Unexpected .sphys header size");
static_assert(sizeof(FVector3f) == 12, "Unexpected FVector3f layout");
static_assert(sizeof(FVector2f) == 8, "Unexpected FVector2f layout");
static_assert(sizeof(FIntVector) == 12, "Unexpected FIntVector layout");

bool SafeMultiply(uint64 A, uint64 B, uint64& Out)
{
    if (A == 0 || B == 0)
    {
        Out = 0;
        return true;
    }
    if (A > MAX_uint64 / B)
    {
        return false;
    }
    Out = A * B;
    return true;
}

bool JsonNumberToUInt64(double Value, uint64& Out)
{
    if (!FMath::IsFinite(Value) || Value < 0.0)
    {
        return false;
    }

    const double Rounded = FMath::RoundToDouble(Value);
    if (!FMath::IsNearlyEqual(Value, Rounded, 1e-6))
    {
        return false;
    }

    // JSON numbers are doubles. Runtime assets are expected to be far below
    // the exact-integer limit of IEEE-754.
    constexpr double MaxExactJsonInteger = 9007199254740991.0; // 2^53 - 1
    if (Rounded > MaxExactJsonInteger)
    {
        return false;
    }

    Out = static_cast<uint64>(Rounded);
    return true;
}

bool ReadStringArray(
    const TSharedPtr<FJsonObject>& Object,
    const FString& Field,
    TArray<FString>& Out
)
{
    Out.Reset();
    if (!Object.IsValid() || !Object->HasTypedField<EJson::Array>(Field))
    {
        return false;
    }

    const TArray<TSharedPtr<FJsonValue>>& Values = Object->GetArrayField(Field);
    Out.Reserve(Values.Num());
    for (const TSharedPtr<FJsonValue>& Value : Values)
    {
        FString Item;
        if (!Value.IsValid() || !Value->TryGetString(Item))
        {
            Out.Reset();
            return false;
        }
        Out.Add(MoveTemp(Item));
    }
    return true;
}
}

void FSapiensPhysicsRuntimeAsset::Reset()
{
    bLoaded = false;
    LoadedFilePath.Reset();
    ManifestJson.Reset();
    Kind = EHumanAssetRuntimeKind::Unknown;
    Schema.Reset();
    SourceImagePath.Reset();
    SourceSha256.Reset();
    GeometryEngine.Reset();
    NativeGeometryPath.Reset();
    ScaleStatus.Reset();
    ScaleHash.Reset();
    GlobalScaleFactor = 1.0;
    Storage.Reset();
    Chunks.Reset();
    JointNames.Reset();
}

int32 FSapiensPhysicsRuntimeAsset::DTypeElementSize(const FString& DType)
{
    if (DType == TEXT("f16")) return 2;
    if (DType == TEXT("f32")) return 4;
    if (DType == TEXT("i32")) return 4;
    if (DType == TEXT("u8")) return 1;
    return 0;
}

bool FSapiensPhysicsRuntimeAsset::LoadFromFile(
    const FString& FilePath,
    FString& OutError
)
{
    Reset();
    OutError.Reset();

#if !PLATFORM_LITTLE_ENDIAN
    OutError = TEXT("Human Asset runtime containers currently require a little-endian runtime");
    return false;
#endif

    const FString AbsolutePath = FPaths::ConvertRelativePathToFull(FilePath);
    if (!FFileHelper::LoadFileToArray(Storage, *AbsolutePath))
    {
        OutError = FString::Printf(TEXT("Could not read Human Asset container: %s"), *AbsolutePath);
        Reset();
        return false;
    }

    if (Storage.Num() < static_cast<int32>(sizeof(FSphysicsFileHeader)))
    {
        OutError = TEXT("Human Asset container is smaller than its fixed header");
        Reset();
        return false;
    }

    FSphysicsFileHeader Header{};
    FMemory::Memcpy(&Header, Storage.GetData(), sizeof(Header));

    static const ANSICHAR PhysicsMagic[8] = {'S','P','H','Y','S','0','0','1'};
    static const ANSICHAR AppearanceMagic[8] = {'S','A','P','P','0','0','0','1'};

    FString ExpectedSchema;
    if (FMemory::Memcmp(Header.Magic, PhysicsMagic, sizeof(PhysicsMagic)) == 0)
    {
        Kind = EHumanAssetRuntimeKind::Physics;
        ExpectedSchema = TEXT("sphysics.runtime.v1");
    }
    else if (FMemory::Memcmp(Header.Magic, AppearanceMagic, sizeof(AppearanceMagic)) == 0)
    {
        Kind = EHumanAssetRuntimeKind::Appearance;
        ExpectedSchema = TEXT("humanasset.appearance.v1");
    }
    else
    {
        OutError = TEXT("Invalid Human Asset container magic");
        Reset();
        return false;
    }

    if (Header.Version != ExpectedVersion)
    {
        OutError = FString::Printf(
            TEXT("Unsupported Human Asset container version %u; expected %u"),
            Header.Version,
            ExpectedVersion
        );
        Reset();
        return false;
    }

    if (Header.EndianMarker != ExpectedEndianMarker)
    {
        OutError = TEXT("Human Asset container endian marker mismatch");
        Reset();
        return false;
    }

    const uint64 ActualSize = static_cast<uint64>(Storage.Num());
    if (Header.FileSize != ActualSize)
    {
        OutError = FString::Printf(
            TEXT("Human Asset container file-size mismatch: header=%llu actual=%llu"),
            static_cast<unsigned long long>(Header.FileSize),
            static_cast<unsigned long long>(ActualSize)
        );
        Reset();
        return false;
    }

    if (Header.DataOffset != ExpectedHeaderSize)
    {
        OutError = FString::Printf(
            TEXT("Unexpected Human Asset container data offset: %llu"),
            static_cast<unsigned long long>(Header.DataOffset)
        );
        Reset();
        return false;
    }

    if (Header.ManifestOffset < Header.DataOffset
        || Header.ManifestOffset > ActualSize
        || Header.ManifestSize > ActualSize - Header.ManifestOffset)
    {
        OutError = TEXT("Human Asset manifest bounds are invalid");
        Reset();
        return false;
    }

    if (Header.ManifestSize > static_cast<uint64>(MAX_int32))
    {
        OutError = TEXT("Human Asset manifest is too large");
        Reset();
        return false;
    }

    const ANSICHAR* ManifestUtf8 = reinterpret_cast<const ANSICHAR*>(
        Storage.GetData() + Header.ManifestOffset
    );
    FUTF8ToTCHAR Converted(
        ManifestUtf8,
        static_cast<int32>(Header.ManifestSize)
    );
    ManifestJson = FString(Converted.Length(), Converted.Get());

    TSharedPtr<FJsonObject> Root;
    const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(ManifestJson);
    if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
    {
        OutError = TEXT("Could not parse Human Asset JSON manifest");
        Reset();
        return false;
    }

    if (!Root->TryGetStringField(TEXT("schema"), Schema)
        || Schema != ExpectedSchema)
    {
        OutError = FString::Printf(
            TEXT("Container schema %s does not match expected %s"),
            *Schema,
            *ExpectedSchema
        );
        Reset();
        return false;
    }

    if (!ValidateAndIndexManifest(
        Header.DataOffset,
        Header.ManifestOffset,
        Root,
        OutError
    ))
    {
        Reset();
        return false;
    }

    if (Root->HasTypedField<EJson::Object>(TEXT("source")))
    {
        const TSharedPtr<FJsonObject> Source = Root->GetObjectField(TEXT("source"));
        Source->TryGetStringField(TEXT("image_path"), SourceImagePath);
        Source->TryGetStringField(TEXT("sha256"), SourceSha256);
    }

    if (Root->HasTypedField<EJson::Object>(TEXT("metadata")))
    {
        const TSharedPtr<FJsonObject> Metadata = Root->GetObjectField(TEXT("metadata"));
        if (Metadata->HasTypedField<EJson::Object>(TEXT("physics")))
        {
            const TSharedPtr<FJsonObject> Physics = Metadata->GetObjectField(TEXT("physics"));
            ReadStringArray(Physics, TEXT("joint_names"), JointNames);
        }
    }

    Root->TryGetStringField(TEXT("geometry_engine"), GeometryEngine);

    if (Root->HasTypedField<EJson::Object>(TEXT("native_geometry")))
    {
        const TSharedPtr<FJsonObject> NativeGeometry = Root->GetObjectField(TEXT("native_geometry"));
        NativeGeometry->TryGetStringField(TEXT("path"), NativeGeometryPath);
    }

    if (Root->HasTypedField<EJson::Object>(TEXT("scale")))
    {
        const TSharedPtr<FJsonObject> Scale = Root->GetObjectField(TEXT("scale"));
        Scale->TryGetStringField(TEXT("status"), ScaleStatus);
        Scale->TryGetStringField(TEXT("scale_hash"), ScaleHash);

        double ScaleFactor = 1.0;
        if (Scale->TryGetNumberField(TEXT("global_scale_factor"), ScaleFactor)
            && FMath::IsFinite(ScaleFactor)
            && ScaleFactor > 0.0)
        {
            GlobalScaleFactor = ScaleFactor;
        }
    }

    LoadedFilePath = AbsolutePath;
    bLoaded = true;
    return true;
}

bool FSapiensPhysicsRuntimeAsset::ValidateAndIndexManifest(
    uint64 DataOffset,
    uint64 ManifestOffset,
    const TSharedPtr<FJsonObject>& Root,
    FString& OutError
)
{
    if (!Root.IsValid() || !Root->HasTypedField<EJson::Array>(TEXT("chunks")))
    {
        OutError = TEXT("Human Asset manifest has no chunks array");
        return false;
    }

    const TArray<TSharedPtr<FJsonValue>>& Values = Root->GetArrayField(TEXT("chunks"));
    Chunks.Reserve(Values.Num());

    for (const TSharedPtr<FJsonValue>& Value : Values)
    {
        if (!Value.IsValid() || Value->Type != EJson::Object)
        {
            OutError = TEXT("Human Asset chunks array contains a non-object entry");
            return false;
        }

        const TSharedPtr<FJsonObject> Object = Value->AsObject();
        FString NameString;
        FString DType;
        double OffsetNumber = -1.0;
        double NumBytesNumber = -1.0;

        if (!Object->TryGetStringField(TEXT("name"), NameString)
            || NameString.IsEmpty()
            || !Object->TryGetStringField(TEXT("dtype"), DType)
            || !Object->TryGetNumberField(TEXT("offset"), OffsetNumber)
            || !Object->TryGetNumberField(TEXT("nbytes"), NumBytesNumber)
            || !Object->HasTypedField<EJson::Array>(TEXT("shape")))
        {
            OutError = TEXT("Malformed Human Asset chunk descriptor");
            return false;
        }

        uint64 Offset = 0;
        uint64 NumBytes = 0;
        if (!JsonNumberToUInt64(OffsetNumber, Offset)
            || !JsonNumberToUInt64(NumBytesNumber, NumBytes))
        {
            OutError = FString::Printf(
                TEXT("Invalid offset/size for Human Asset chunk %s"),
                *NameString
            );
            return false;
        }

        const int32 ElementSize = DTypeElementSize(DType);
        if (ElementSize == 0)
        {
            OutError = FString::Printf(
                TEXT("Unsupported dtype %s in Human Asset chunk %s"),
                *DType,
                *NameString
            );
            return false;
        }

        if (Offset % ExpectedChunkAlignment != 0)
        {
            OutError = FString::Printf(
                TEXT("Human Asset chunk %s is not %llu-byte aligned"),
                *NameString,
                static_cast<unsigned long long>(ExpectedChunkAlignment)
            );
            return false;
        }

        if (Offset < DataOffset
            || Offset > ManifestOffset
            || NumBytes > ManifestOffset - Offset)
        {
            OutError = FString::Printf(
                TEXT("Human Asset chunk %s is outside the data region"),
                *NameString
            );
            return false;
        }

        FSapiensPhysicsRuntimeChunk Chunk;
        Chunk.Name = FName(*NameString);
        Chunk.DType = DType;
        Chunk.Offset = Offset;
        Chunk.NumBytes = NumBytes;
        Chunk.ElementSize = ElementSize;

        if (Chunks.Contains(Chunk.Name))
        {
            OutError = FString::Printf(
                TEXT("Duplicate Human Asset chunk name: %s"),
                *NameString
            );
            return false;
        }

        uint64 ElementCount = 1;
        const TArray<TSharedPtr<FJsonValue>>& ShapeValues = Object->GetArrayField(TEXT("shape"));
        Chunk.Shape.Reserve(ShapeValues.Num());

        for (const TSharedPtr<FJsonValue>& ShapeValue : ShapeValues)
        {
            double DimNumber = -1.0;
            if (!ShapeValue.IsValid() || !ShapeValue->TryGetNumber(DimNumber))
            {
                OutError = FString::Printf(
                    TEXT("Invalid shape in Human Asset chunk %s"),
                    *NameString
                );
                return false;
            }

            uint64 Dim = 0;
            if (!JsonNumberToUInt64(DimNumber, Dim)
                || Dim > static_cast<uint64>(MAX_int64))
            {
                OutError = FString::Printf(
                    TEXT("Invalid shape dimension in Human Asset chunk %s"),
                    *NameString
                );
                return false;
            }

            Chunk.Shape.Add(static_cast<int64>(Dim));
            uint64 NextCount = 0;
            if (!SafeMultiply(ElementCount, Dim, NextCount))
            {
                OutError = FString::Printf(
                    TEXT("Shape overflow in Human Asset chunk %s"),
                    *NameString
                );
                return false;
            }
            ElementCount = NextCount;
        }

        if (ShapeValues.Num() == 0)
        {
            ElementCount = 1;
        }

        uint64 ExpectedBytes = 0;
        if (!SafeMultiply(
            ElementCount,
            static_cast<uint64>(ElementSize),
            ExpectedBytes
        ) || ExpectedBytes != NumBytes)
        {
            OutError = FString::Printf(
                TEXT("Byte-size mismatch in Human Asset chunk %s"),
                *NameString
            );
            return false;
        }

        Chunk.ElementCount = ElementCount;
        Chunks.Add(Chunk.Name, MoveTemp(Chunk));
    }

    return true;
}

const FSapiensPhysicsRuntimeChunk* FSapiensPhysicsRuntimeAsset::FindChunk(
    FName Name
) const
{
    return Chunks.Find(Name);
}

bool FSapiensPhysicsRuntimeAsset::GetChunkData(
    FName Name,
    const uint8*& OutData,
    uint64& OutNumBytes
) const
{
    OutData = nullptr;
    OutNumBytes = 0;

    if (!bLoaded)
    {
        return false;
    }

    const FSapiensPhysicsRuntimeChunk* Chunk = FindChunk(Name);
    if (!Chunk)
    {
        return false;
    }

    if (Chunk->Offset > static_cast<uint64>(Storage.Num())
        || Chunk->NumBytes > static_cast<uint64>(Storage.Num()) - Chunk->Offset)
    {
        return false;
    }

    OutData = Storage.GetData() + Chunk->Offset;
    OutNumBytes = Chunk->NumBytes;
    return true;
}

bool FSapiensPhysicsRuntimeAsset::CopyFloat3Chunk(
    FName Name,
    TArray<FVector3f>& OutValues,
    FString& OutError
) const
{
    return CopyFlatChunkChecked(
        Name,
        TEXT("f32"),
        3,
        OutValues,
        OutError
    );
}

bool FSapiensPhysicsRuntimeAsset::CopyFloat2Chunk(
    FName Name,
    TArray<FVector2f>& OutValues,
    FString& OutError
) const
{
    return CopyFlatChunkChecked(
        Name,
        TEXT("f32"),
        2,
        OutValues,
        OutError
    );
}

bool FSapiensPhysicsRuntimeAsset::CopyInt3Chunk(
    FName Name,
    TArray<FIntVector>& OutValues,
    FString& OutError
) const
{
    return CopyFlatChunkChecked(
        Name,
        TEXT("i32"),
        3,
        OutValues,
        OutError
    );
}

bool FSapiensPhysicsRuntimeAsset::CopyFloatChunk(
    FName Name,
    TArray<float>& OutValues,
    FString& OutError
) const
{
    return CopyFlatChunkChecked(
        Name,
        TEXT("f32"),
        0,
        OutValues,
        OutError
    );
}

bool FSapiensPhysicsRuntimeAsset::CopyInt32Chunk(
    FName Name,
    TArray<int32>& OutValues,
    FString& OutError
) const
{
    return CopyFlatChunkChecked(
        Name,
        TEXT("i32"),
        0,
        OutValues,
        OutError
    );
}

bool FSapiensPhysicsRuntimeAsset::CopyUInt8Chunk(
    FName Name,
    TArray<uint8>& OutValues,
    FString& OutError
) const
{
    return CopyFlatChunkChecked(
        Name,
        TEXT("u8"),
        0,
        OutValues,
        OutError
    );
}
