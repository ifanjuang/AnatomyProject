#include "GaussianSurfaceBindings.h"
#include "SapiensPhysicsRuntimeAsset.h"
#include "Containers/BitArray.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace
{
bool Finite(const FVector3d& P)
{
    return FMath::IsFinite(P.X) && FMath::IsFinite(P.Y) && FMath::IsFinite(P.Z);
}

bool ReadVec(const TArray<TSharedPtr<FJsonValue>>& Values, FVector3d& Out)
{
    double V[3];
    if (Values.Num()!=3) return false;
    for (int32 I=0; I<3; ++I)
        if (!Values[I].IsValid() || !Values[I]->TryGetNumber(V[I]) || !FMath::IsFinite(V[I])) return false;
    Out=FVector3d(V[0],V[1],V[2]);
    return true;
}

bool IsSha256(const FString& Value)
{
    if (Value.Len()!=64) return false;
    for (const TCHAR C : Value)
        if (!((C>=TEXT('0') && C<=TEXT('9')) || (C>=TEXT('a') && C<=TEXT('f')) || (C>=TEXT('A') && C<=TEXT('F')))) return false;
    return true;
}

bool StringIs(const TSharedPtr<FJsonObject>& Object, const TCHAR* Key, const TCHAR* Value)
{
    FString Actual;
    return Object.IsValid() && Object->TryGetStringField(Key,Actual) && Actual==Value;
}
}

bool FGaussianBindingSimilarity::IsValid() const
{
    if (!FMath::IsFinite(Scale) || Scale<=0 || !Finite(Translation)) return false;
    for (int32 I=0; I<3; ++I)
    {
        if (!Finite(Rows[I])) return false;
        for (int32 J=0; J<3; ++J)
            if (!FMath::IsNearlyEqual(FVector3d::DotProduct(Rows[I],Rows[J]),I==J?1.0:0.0,1e-8)) return false;
    }
    return FMath::IsNearlyEqual(FVector3d::DotProduct(Rows[0],FVector3d::CrossProduct(Rows[1],Rows[2])),1.0,1e-8);
}

FVector3d FGaussianBindingSimilarity::ToLocked(const FVector3d& P) const
{
    return Scale*FVector3d(FVector3d::DotProduct(Rows[0],P),FVector3d::DotProduct(Rows[1],P),FVector3d::DotProduct(Rows[2],P))+Translation;
}

FVector3d FGaussianBindingSimilarity::ToSource(const FVector3d& P) const
{
    const FVector3d Q=(P-Translation)/Scale;
    return Q.X*Rows[0]+Q.Y*Rows[1]+Q.Z*Rows[2];
}

void FGaussianSurfaceBindings::Reset()
{
    Owners.Reset(); Similarity=FGaussianBindingSimilarity{}; BoundCount=0;
}

bool FGaussianSurfaceBindings::Load(const FSapiensPhysicsRuntimeAsset& Asset,
    const FString& VerifiedSourceSha256, int32 ExpectedCount, FString& OutError)
{
    Reset(); OutError.Reset();
    auto Fail=[&](const TCHAR* Error){OutError=Error; return false;};
    if (!Asset.IsLoaded() || Asset.GetKind()!=EHumanAssetRuntimeKind::Physics ||
        !IsSha256(VerifiedSourceSha256) || ExpectedCount<=0)
        return Fail(TEXT("Expected validated physics asset and verified source identity"));
    TSharedPtr<FJsonObject> Root;
    const TSharedRef<TJsonReader<>> Reader=TJsonReaderFactory<>::Create(Asset.GetManifestJson());
    if (!FJsonSerializer::Deserialize(Reader,Root) || !Root.IsValid() ||
        !Root->HasTypedField<EJson::Object>(TEXT("gaussian_binding")))
        return Fail(TEXT("Missing Gaussian binding extension"));
    const TSharedPtr<FJsonObject> B=Root->GetObjectField(TEXT("gaussian_binding"));
    bool bDiagnostic=false;
    FString Sha;
    double Count=0, DeclaredBound=0;
    if (!StringIs(B,TEXT("schema"),TEXT("gs.surface_binding.v1")) ||
        !StringIs(B,TEXT("source_order"),TEXT("ply_vertex")) ||
        !StringIs(B,TEXT("source_frame"),TEXT("opencv_camera_m")) ||
        !StringIs(B,TEXT("target_frame"),TEXT("scale_locked_opencv_camera_m")) ||
        !StringIs(B,TEXT("renderer"),TEXT("gsplat")) ||
        !B->TryGetBoolField(TEXT("diagnostic_only"),bDiagnostic) || !bDiagnostic ||
        !B->TryGetStringField(TEXT("source_geometry_sha256"),Sha) ||
        !Sha.Equals(VerifiedSourceSha256,ESearchCase::IgnoreCase) ||
        !B->TryGetNumberField(TEXT("gaussian_count"),Count) || Count!=ExpectedCount ||
        !B->TryGetNumberField(TEXT("bound_count"),DeclaredBound) ||
        !B->HasTypedField<EJson::Object>(TEXT("source_to_locked")))
        return Fail(TEXT("Gaussian binding identity or schema mismatch"));

    FGaussianBindingSimilarity Sim;
    const TSharedPtr<FJsonObject> S=B->GetObjectField(TEXT("source_to_locked"));
    if (!S->TryGetNumberField(TEXT("scale"),Sim.Scale) ||
        !S->HasTypedField<EJson::Array>(TEXT("rotation")) ||
        !S->HasTypedField<EJson::Array>(TEXT("translation_m")) ||
        !ReadVec(S->GetArrayField(TEXT("translation_m")),Sim.Translation))
        return Fail(TEXT("Missing correspondence transform"));
    const auto& R=S->GetArrayField(TEXT("rotation"));
    if (R.Num()!=3) return Fail(TEXT("Invalid rotation shape"));
    for (int32 I=0; I<3; ++I)
    {
        if (!R[I].IsValid() || R[I]->Type!=EJson::Array ||
            !ReadVec(R[I]->AsArray(),Sim.Rows[I]))
            return Fail(TEXT("Invalid rotation row"));
    }
    if (!Sim.IsValid()) return Fail(TEXT("Invalid proper similarity"));
    const auto* Faces=Asset.FindChunk(TEXT("physics.body_faces"));
    if (!Faces || Faces->DType!=TEXT("i32") || Faces->Shape.Num()!=2 ||
        Faces->Shape[1]!=3 || Faces->Shape[0]<=0 || Faces->Shape[0]>MAX_int32)
        return Fail(TEXT("Invalid mechanical face chunk"));
    TArray<int32> Local;
    if (!Asset.CopyInt32Chunk(TEXT("gaussian.binding_face"),Local,OutError)) return false;
    if (Local.Num()!=ExpectedCount) return Fail(TEXT("Binding count mismatch"));
    int32 Bound=0;
    for (int32 Id : Local)
    {
        if (Id < -1 || Id>=Faces->Shape[0]) return Fail(TEXT("Binding face out of bounds"));
        Bound+=(Id>=0);
    }
    if (Bound<=0 || DeclaredBound!=Bound) return Fail(TEXT("Bound count mismatch"));
    Owners=MoveTemp(Local); Similarity=Sim; BoundCount=Bound;
    return true;
}

bool FGaussianSurfaceBindings::RemapOwners(TConstArrayView<int32> SourceOwners,
    TConstArrayView<int32> PackedToSource, TArray<int32>& OutOwners, FString& OutError)
{
    // Do not modify the destination until validation succeeds. Source and
    // destination may alias at a caller; read everything before moving.
    OutError.Reset();
    const int32 Count=SourceOwners.Num();
    if (Count<=0 || PackedToSource.Num()!=Count)
    {
        OutError=TEXT("Missing or incomplete source permutation"); return false;
    }
    TBitArray<> Seen(false,Count);
    TArray<int32> Local; Local.SetNumUninitialized(Count);
    for (int32 Packed=0; Packed<Count; ++Packed)
    {
        const int32 Source=PackedToSource[Packed];
        if (Source<0 || Source>=Count || Seen[Source] || SourceOwners[Source]<-1)
        {
            OutError=TEXT("Invalid source permutation or owner"); return false;
        }
        Seen[Source]=true; Local[Packed]=SourceOwners[Source];
    }
    OutOwners=MoveTemp(Local);
    return true;
}

bool FGaussianSurfaceBindings::BuildRendererOrder(TConstArrayView<int32> PackedToSource,
    TArray<int32>& OutOwners, FString& OutError) const
{
    return RemapOwners(Owners,PackedToSource,OutOwners,OutError);
}
