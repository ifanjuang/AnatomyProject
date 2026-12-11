#include "SplatFolderAsset.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace {
 TCHAR Fold(TCHAR C) { return C>=TEXT('A') && C<=TEXT('Z') ? C+32 : C; }
 bool Digit(TCHAR C) { return C>=TEXT('0') && C<=TEXT('9'); }
 FString FoldName(FString S) { for (int32 I=0;I<S.Len();++I) S[I]=Fold(S[I]); return S; }
}

bool USplatFolderAssetLibrary::NaturalLess(const FString& A,const FString& B) {
 int32 I=0,J=0;
 while (I<A.Len() && J<B.Len()) {
  if (Digit(A[I]) && Digit(B[J])) {
   int32 P=I,Q=J;
   while (I<A.Len() && Digit(A[I])) ++I;
   while (J<B.Len() && Digit(B[J])) ++J;
   while (P<I && A[P]==TEXT('0')) ++P;
   while (Q<J && B[Q]==TEXT('0')) ++Q;
   if (I-P!=J-Q) return I-P<J-Q;
   while (P<I && A[P]==B[Q]) { ++P; ++Q; }
   if (P<I) return A[P]<B[Q];
  } else {
   const TCHAR X=Fold(A[I]),Y=Fold(B[J]);
   if (X!=Y) return X<Y;
   ++I; ++J;
  }
 }
 if (I<A.Len()) return false;
 if (J<B.Len()) return true;
 return A.Compare(B,ESearchCase::CaseSensitive)<0;
}

bool USplatFolderAssetLibrary::InspectAsset(const FString& Directory,FSplatFolderAsset& Asset,FString& Error) {
 Asset=FSplatFolderAsset{};
 Error.Reset();
 auto Fail=[&](const TCHAR* Message) { Error=Message; return false; };
 if (Directory.IsEmpty()) return Fail(TEXT("Expected asset directory"));
 FString Root=FPaths::ConvertRelativePathToFull(Directory);
 FPaths::NormalizeDirectoryName(Root);
 if (!IFileManager::Get().DirectoryExists(*Root)) return Fail(TEXT("Asset directory does not exist"));
 TArray<FString> Names;
 IFileManager::Get().FindFiles(Names,*FPaths::Combine(Root,TEXT("*")),true,false);
 TSet<FString> Seen;
 TArray<FString> FrameNames;
 FString Manifest;
 FSplatFolderAsset Result;
 Result.Directory=Root;
 for (const FString& Name:Names) {
  const FString Key=FoldName(Name);
  const bool bPly=Key.EndsWith(TEXT(".ply"),ESearchCase::CaseSensitive);
  if (!bPly && Key!=TEXT("asset.json") && Key!=TEXT("appearance.sapp") &&
      Key!=TEXT("physics.sphys") && Key!=TEXT("preview.jpg")) continue;
  if (Seen.Contains(Key)) return Fail(TEXT("Ambiguous asset filename"));
  Seen.Add(Key);
  const FString Full=FPaths::Combine(Root,Name);
  if (bPly) {
   if (FrameNames.Num()>=100000) return Fail(TEXT("Too many direct PLY frames"));
   FrameNames.Add(Name);
  } else if (Key==TEXT("asset.json")) Manifest=Full;
  else if (Key==TEXT("appearance.sapp")) Result.AppearanceCandidate=Full;
  else if (Key==TEXT("physics.sphys")) Result.PhysicsCandidate=Full;
  else if (Key==TEXT("preview.jpg")) Result.PreviewPath=Full;
 }
 if (FrameNames.IsEmpty()) return Fail(TEXT("Expected at least one direct PLY file"));
 FrameNames.Sort([](const FString& A,const FString& B) { return NaturalLess(A,B); });
 for (const FString& Name:FrameNames) Result.Frames.Add(FPaths::Combine(Root,Name));
 if (!Manifest.IsEmpty()) {
  const int64 Size=IFileManager::Get().FileSize(*Manifest);
  if (Size<1 || Size>65536) return Fail(TEXT("Invalid asset.json size"));
  FString Raw;
  TSharedPtr<FJsonObject> Meta;
  if (!FFileHelper::LoadFileToString(Raw,*Manifest) ||
      !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Raw),Meta) || !Meta.IsValid())
   return Fail(TEXT("Invalid asset.json"));
  auto ReadNumber=[&](const TCHAR* Name,double& Value,double Min,double Max,bool Required) {
   if (!Meta->HasField(Name)) return !Required;
   return Meta->HasTypedField<EJson::Number>(Name) && Meta->TryGetNumberField(Name,Value)
       && FMath::IsFinite(Value) && Value>=Min && Value<=Max;
  };
  double Schema=0;
  if (!ReadNumber(TEXT("schema_version"),Schema,1.,1.,true))
   return Fail(TEXT("Unsupported asset.json schema_version"));
  if (!ReadNumber(TEXT("fps"),Result.FPS,1.,240.,false)) return Fail(TEXT("Invalid FPS"));
  if (!ReadNumber(TEXT("source_scale"),Result.SourceScale,1.e-6,1.e6,false))
   return Fail(TEXT("Invalid source scale"));
 }
 Asset=MoveTemp(Result);
 return true;
}
