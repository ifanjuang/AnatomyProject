#include "SplatFolderAsset.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatFolderAssetTest,"Splatviewer.Library.FolderAsset",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FSplatFolderAssetTest::RunTest(const FString& Parameters) {
 const FString Root=FPaths::Combine(FPaths::ProjectSavedDir(),TEXT("AssetTests"),FGuid::NewGuid().ToString(EGuidFormats::Digits));
 IFileManager& Files=IFileManager::Get();
 if (!Files.MakeDirectory(*Root,true)) { AddError(TEXT("Cannot create test folder")); return false; }
 struct FCleanup { FString Path; ~FCleanup() { IFileManager::Get().DeleteDirectory(*Path,false,true); } } Cleanup{Root};
 auto Put=[&](const TCHAR* Name,const TCHAR* Value=TEXT("fixture")) {
  return FFileHelper::SaveStringToFile(Value,*FPaths::Combine(Root,Name),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
 };
 FSplatFolderAsset A; FString Error;
 TestFalse(TEXT("No direct PLY is not an asset"),USplatFolderAssetLibrary::InspectAsset(Root,A,Error));
 if (!Put(TEXT("frame_10.ply")) || !Put(TEXT("frame_2.ply")) || !Put(TEXT("frame_0002.ply")) ||
     !Put(TEXT("appearance.sapp")) || !Put(TEXT("physics.sphys")) || !Put(TEXT("preview.jpg"))) {
  AddError(TEXT("Fixture write failed")); return false;
 }
 if (!TestTrue(TEXT("Folder recognized"),USplatFolderAssetLibrary::InspectAsset(Root,A,Error))) return false;
 TestEqual(TEXT("Three frames"),A.Frames.Num(),3);
 if (A.Frames.Num()==3) {
  TestEqual(TEXT("Leading zeros tie"),FPaths::GetCleanFilename(A.Frames[0]),FString(TEXT("frame_0002.ply")));
  TestEqual(TEXT("Natural two before ten"),FPaths::GetCleanFilename(A.Frames[1]),FString(TEXT("frame_2.ply")));
  TestEqual(TEXT("Ten last"),FPaths::GetCleanFilename(A.Frames[2]),FString(TEXT("frame_10.ply")));
 }
 TestEqual(TEXT("FPS unspecified"),A.FPS,0.);
 TestEqual(TEXT("Default source multiplier"),A.SourceScale,1.);
 TestFalse(TEXT("Appearance candidate"),A.AppearanceCandidate.IsEmpty());
 TestFalse(TEXT("Physics candidate"),A.PhysicsCandidate.IsEmpty());
 TestTrue(TEXT("Write valid metadata"),Put(TEXT("asset.json"),TEXT("{\"schema_version\":1,\"fps\":29.97,\"source_scale\":0.5}")));
 TestTrue(TEXT("Valid manifest"),USplatFolderAssetLibrary::InspectAsset(Root,A,Error));
 TestEqual(TEXT("Manifest FPS"),A.FPS,29.97);
 TestEqual(TEXT("Manifest scale"),A.SourceScale,.5);
 TestTrue(TEXT("Write invalid metadata"),Put(TEXT("asset.json"),TEXT("{\"schema_version\":1,\"fps\":false}")));
 TestFalse(TEXT("Boolean is not FPS"),USplatFolderAssetLibrary::InspectAsset(Root,A,Error));
 TestTrue(TEXT("Rejected asset reset"),A.Frames.IsEmpty());
 TestTrue(TEXT("Long digit runs without integer overflow"),USplatFolderAssetLibrary::NaturalLess(TEXT("f999999999999999999999.ply"),TEXT("f1000000000000000000000.ply")));
 return true;
}
#endif
