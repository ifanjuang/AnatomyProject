#include "AnatomyFleshImportCommandlet.h"
#include "AnatomyFleshGravity.h"

#include "AssetRegistry/AssetRegistryModule.h"
#include "ChaosFlesh/FleshAsset.h"
#include "ChaosFlesh/FleshCollection.h"
#include "Dom/JsonObject.h"
#include "GeometryCollection/Facades/CollectionVertexBoneWeightsFacade.h"
#include "GeometryCollection/GeometryCollection.h"
#include "HAL/FileManager.h"
#include "Misc/EngineVersion.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "Serialization/JsonSerializer.h"
#include "UObject/Package.h"
#include "UObject/SavePackage.h"
#include "UObject/UObjectGlobals.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, AnatomyFleshImport)

namespace
{
using FJsonValues = TArray<TSharedPtr<FJsonValue>>;
using AnatomyFlesh::FFixture;

bool ReadIndex(const TSharedPtr<FJsonValue>& Value, int32 UpperBound, int32& Out)
{
    double Number = 0;
    if (!Value || Value->Type != EJson::Number || !Value->TryGetNumber(Number)
        || !FMath::IsFinite(Number) || Number < 0 || Number >= UpperBound)
    {
        return false;
    }
    Out = static_cast<int32>(Number);
    return static_cast<double>(Out) == Number;
}

const FJsonValues* ReadRow(const TSharedPtr<FJsonValue>& Value, int32 Size)
{
    if (!Value || Value->Type != EJson::Array || Value->AsArray().Num() != Size)
    {
        return nullptr;
    }
    return &Value->AsArray();
}

bool ReadFixture(const FString& Filename, FFixture& Out, FString& Error)
{
    FString Text;
    TSharedPtr<FJsonObject> Root;
    if (!FFileHelper::LoadFileToString(Text, *Filename)
        || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root)
    {
        Error = TEXT("Could not read the fixture JSON");
        return false;
    }

    FString Schema, Frame;
    const FJsonValues* Vertices = nullptr;
    const FJsonValues* Tets = nullptr;
    const FJsonValues* Fixed = nullptr;
    if (!Root->TryGetStringField(TEXT("schema"), Schema) || Schema != TEXT("gs.flesh_fixed_wall_import.v1")
        || !Root->TryGetStringField(TEXT("frame"), Frame) || Frame != TEXT("ue_x_forward_z_up_cm")
        || !Root->TryGetStringField(TEXT("source_case_sha256"), Out.SourceCaseSha) || Out.SourceCaseSha.Len() != 64
        || !Root->TryGetArrayField(TEXT("vertices_cm"), Vertices) || Vertices->Num() < 4
        || !Root->TryGetArrayField(TEXT("tetrahedra"), Tets) || Tets->IsEmpty()
        || !Root->TryGetArrayField(TEXT("fixed_indices"), Fixed) || Fixed->IsEmpty()
        || !ReadIndex(Root->TryGetField(TEXT("marker_index")), Vertices->Num(), Out.Marker))
    {
        Error = TEXT("Unexpected fixture schema, units or missing geometry");
        return false;
    }

    for (const TSharedPtr<FJsonValue>& Value : *Vertices)
    {
        const FJsonValues* Row = ReadRow(Value, 3);
        FVector Vertex;
        for (int32 Axis = 0; Axis < 3; ++Axis)
        {
            if (!Row || !(*Row)[Axis] || (*Row)[Axis]->Type != EJson::Number
                || !(*Row)[Axis]->TryGetNumber(Vertex[Axis]) || !FMath::IsFinite(Vertex[Axis]))
            {
                Error = TEXT("Each vertex must have three finite coordinates");
                return false;
            }
        }
        if (Vertex.X < 0 || FVector3f(Vertex).ContainsNaN())
        {
            Error = TEXT("Vertex is behind the wall or outside the Flesh position range");
            return false;
        }
        Out.Vertices.Add(Vertex);
    }

    for (const TSharedPtr<FJsonValue>& Value : *Tets)
    {
        const FJsonValues* Row = ReadRow(Value, 4);
        int32 Corners[4];
        for (int32 Corner = 0; Corner < 4; ++Corner)
        {
            if (!Row || !ReadIndex((*Row)[Corner], Out.Vertices.Num(), Corners[Corner]))
            {
                Error = TEXT("Invalid tetrahedron vertex index");
                return false;
            }
        }
        // Check the orientation of the positions Chaos will actually store.
        const FVector A{FVector3f(Out.Vertices[Corners[0]])};
        const FVector B{FVector3f(Out.Vertices[Corners[1]])};
        const FVector C{FVector3f(Out.Vertices[Corners[2]])};
        const FVector D{FVector3f(Out.Vertices[Corners[3]])};
        const double SixVolume = AnatomyFlesh::SignedVolumeTimesSix(A, B, C, D);
        if (!FMath::IsFinite(SixVolume) || SixVolume <= 0.)
        {
            Error = TEXT("Inverted or flat tetrahedron in imported centimetre coordinates");
            return false;
        }
        Out.Tets.Emplace(Corners[0], Corners[1], Corners[2], Corners[3]);
    }

    TArray<int32> Wall;
    for (int32 Index = 0; Index < Out.Vertices.Num(); ++Index)
    {
        if (Out.Vertices[Index].X == 0.)
        {
            Wall.Add(Index);
        }
    }
    for (const TSharedPtr<FJsonValue>& Value : *Fixed)
    {
        int32 Index;
        if (!ReadIndex(Value, Out.Vertices.Num(), Index))
        {
            Error = TEXT("Invalid anchor index");
            return false;
        }
        Out.Fixed.Add(Index);
    }
    if (Out.Fixed != Wall || Wall.Contains(Out.Marker))
    {
        Error = TEXT("Expected exactly the X=0 wall anchors and a free marker");
        return false;
    }
    return true;
}

bool CheckCollection(const FFleshCollection& Collection, const FFixture& Fixture, FJsonObject& Report)
{
    const auto* Vertices = Collection.FindAttribute<FVector3f>(TEXT("Vertex"), FGeometryCollection::VerticesGroup);
    const auto* Tets = Collection.FindAttribute<FIntVector4>(FTetrahedralCollection::TetrahedronAttribute,
                                                            FTetrahedralCollection::TetrahedralGroup);
    const int32 NumVertices = Vertices ? Vertices->Num() : 0;
    const int32 NumTets = Tets ? Tets->Num() : 0;

    bool PositionsMatch = NumVertices == Fixture.Vertices.Num();
    for (int32 Index = 0; PositionsMatch && Index < NumVertices; ++Index)
    {
        PositionsMatch = (*Vertices)[Index] == FVector3f(Fixture.Vertices[Index]);
    }
    bool TetsMatch = NumTets == Fixture.Tets.Num();
    for (int32 Index = 0; TetsMatch && Index < NumTets; ++Index)
    {
        TetsMatch = (*Tets)[Index] == Fixture.Tets[Index];
    }

    const GeometryCollection::Facades::FVertexBoneWeightsFacade Weights(Collection);
    TArray<int32> Fixed;
    for (int32 Index = 0; Index < NumVertices; ++Index)
    {
        if (Weights.IsKinematicVertex(Index))
        {
            Fixed.Add(Index);
        }
    }
    const bool AnchorsMatch = Fixed == Fixture.Fixed;
    Report.SetBoolField(TEXT("positions_match_float32_cm"), PositionsMatch);
    Report.SetBoolField(TEXT("ordered_tetrahedra_match"), TetsMatch);
    Report.SetBoolField(TEXT("kinematic_indices_match"), AnchorsMatch);
    Report.SetNumberField(TEXT("vertices"), NumVertices);
    Report.SetNumberField(TEXT("tetrahedra"), NumTets);
    Report.SetNumberField(TEXT("fixed_vertices"), Fixed.Num());
    return PositionsMatch && TetsMatch && AnchorsMatch;
}
}

UAnatomyFleshImportCommandlet::UAnatomyFleshImportCommandlet()
{
    IsClient = false;
    IsEditor = true;
    IsServer = false;
    LogToConsole = true;
}

int32 UAnatomyFleshImportCommandlet::Main(const FString& Params)
{
    FString Input, ReportPath, PackageName, TracePath;
    const bool Verify = FParse::Param(*Params, TEXT("VerifyOnly"));
    const bool GravityOn = FParse::Param(*Params, TEXT("GravityOn"));
    const bool GravityOff = FParse::Param(*Params, TEXT("GravityOff"));
    const bool GravitySmoke = GravityOn || GravityOff;
    if (!FParse::Value(*Params, TEXT("FleshInput="), Input)
        || !FParse::Value(*Params, TEXT("FleshReport="), ReportPath)
        || !FParse::Value(*Params, TEXT("FleshPackage="), PackageName)
        || !PackageName.StartsWith(TEXT("/Game/")) || !FPackageName::IsValidLongPackageName(PackageName))
    {
        UE_LOG(LogTemp, Error, TEXT("Expected -FleshInput=path -FleshReport=path -FleshPackage=/Game/Folder/Name"));
        return 1;
    }
    if (GravitySmoke)
    {
        if (!Verify || (GravityOn && GravityOff) || !FParse::Value(*Params, TEXT("GravityTrace="), TracePath))
        {
            UE_LOG(LogTemp, Error, TEXT("Gravity smoke requires -VerifyOnly, one gravity mode and -GravityTrace=path"));
            return 1;
        }
        TracePath = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir(), TracePath);
        if (IFileManager::Get().FileExists(*TracePath))
        {
            UE_LOG(LogTemp, Error, TEXT("Gravity trace already exists: %s"), *TracePath);
            return 1;
        }
    }
    ReportPath = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir(), ReportPath);
    if (IFileManager::Get().FileExists(*ReportPath) || (GravitySmoke && ReportPath == TracePath))
    {
        UE_LOG(LogTemp, Error, TEXT("Report already exists: %s"), *ReportPath);
        return 1;
    }
    FFixture Fixture;
    FString Error;
    if (!ReadFixture(FPaths::ConvertRelativePathToFull(FPaths::ProjectDir(), Input), Fixture, Error))
    {
        UE_LOG(LogTemp, Error, TEXT("%s"), *Error);
        return 1;
    }

    const FString Name = FPackageName::GetShortName(PackageName);
    const FString ObjectPath = PackageName + TEXT(".") + Name;
    const FString PackageFilename = FPackageName::LongPackageNameToFilename(PackageName, FPackageName::GetAssetPackageExtension());
    UFleshAsset* Asset = nullptr;
    if (Verify)
    {
        Asset = LoadObject<UFleshAsset>(nullptr, *ObjectPath);
    }
    else
    {
        if (FPackageName::DoesPackageExist(PackageName) || FindPackage(nullptr, *PackageName))
        {
            UE_LOG(LogTemp, Error, TEXT("Package already exists: %s"), *PackageName);
            return 1;
        }
        TUniquePtr<FFleshCollection> Collection(FFleshCollection::NewFleshCollection(Fixture.Vertices, Fixture.Tets));
        if (!Collection)
        {
            UE_LOG(LogTemp, Error, TEXT("Chaos Flesh could not construct the collection"));
            return 1;
        }
        GeometryCollection::Facades::FVertexBoneWeightsFacade Weights(*Collection);
        Weights.DefineSchema();
        Weights.SetVertexArrayKinematic(Fixture.Fixed);
        UPackage* Package = CreatePackage(*PackageName);
        Asset = NewObject<UFleshAsset>(Package, FName(*Name), RF_Public | RF_Standalone);
        Asset->SetFleshCollection(MoveTemp(Collection));
    }

    if (!Asset || !Asset->GetFleshCollection())
    {
        UE_LOG(LogTemp, Error, TEXT("Flesh collection could not be read: %s"), *ObjectPath);
        return 1;
    }
    const TSharedRef<FJsonObject> Report = MakeShared<FJsonObject>();
    const bool Match = CheckCollection(*Asset->GetFleshCollection(), Fixture, *Report);
    bool GravityPassed = !GravitySmoke;
    if (Match && GravitySmoke)
    {
        const TSharedRef<FJsonObject> GravityReport = MakeShared<FJsonObject>();
        GravityPassed = AnatomyFlesh::RunGravitySmoke(*Asset, Fixture, GravityOn, TracePath, *GravityReport);
        Report->SetObjectField(TEXT("gravity_smoke"), GravityReport);
    }
    bool Saved = false;
    if (Match && !Verify && IFileManager::Get().MakeDirectory(*FPaths::GetPath(PackageFilename), true))
    {
        FSavePackageArgs SaveArgs;
        SaveArgs.TopLevelFlags = RF_Public | RF_Standalone;
        FAssetRegistryModule::AssetCreated(Asset);
        Asset->MarkPackageDirty();
        Saved = UPackage::SavePackage(Asset->GetOutermost(), Asset, *PackageFilename, SaveArgs);
    }
    Report->SetStringField(TEXT("schema"), TEXT("gs.flesh_fixed_wall_readback.v1"));
    const TCHAR* Stage = Verify ? TEXT("reloaded_asset") : TEXT("created_asset");
    if (GravitySmoke)
    {
        Stage = GravityOn ? TEXT("gravity_on") : TEXT("gravity_off");
    }
    const bool Passed = Match && (Verify || Saved) && GravityPassed;
    Report->SetStringField(TEXT("stage"), Stage);
    Report->SetStringField(TEXT("engine_version"), FEngineVersion::Current().ToString());
    Report->SetStringField(TEXT("asset"), ObjectPath);
    Report->SetStringField(TEXT("source_case_sha256"), Fixture.SourceCaseSha);
    Report->SetNumberField(TEXT("marker_index"), Fixture.Marker);
    Report->SetBoolField(TEXT("saved"), Saved);
    Report->SetBoolField(TEXT("passed"), Passed);
    Report->SetBoolField(TEXT("simulation_verified"), false);

    FString ReportText;
    if (!FJsonSerializer::Serialize(Report, TJsonWriterFactory<>::Create(&ReportText))
        || !FFileHelper::SaveStringToFile(ReportText, *ReportPath, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
    {
        UE_LOG(LogTemp, Error, TEXT("Flesh report could not be written: %s"), *ReportPath);
        return 1;
    }
    if (!Passed)
    {
        UE_LOG(LogTemp, Error, TEXT("Flesh check failed; see %s"), *ReportPath);
        return 1;
    }
    return 0;
}
