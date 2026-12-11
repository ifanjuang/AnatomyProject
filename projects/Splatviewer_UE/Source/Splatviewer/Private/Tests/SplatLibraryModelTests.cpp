#include "SplatLibraryModel.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatLibraryModelTest,"Splatviewer.Library.NavigationAndFavorites",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FSplatLibraryModelTest::RunTest(const FString& Parameters) {
 const FString Root=FPaths::ConvertRelativePathToFull(FPaths::Combine(FPaths::ProjectSavedDir(),TEXT("LibraryTests"),FGuid::NewGuid().ToString(EGuidFormats::Digits)));
 IFileManager& Files=IFileManager::Get();
 const FString A=FPaths::Combine(Root,TEXT("Asset2")), B=FPaths::Combine(Root,TEXT("Asset10"));
 if (!Files.MakeDirectory(*A,true) || !Files.MakeDirectory(*B,true)) {
  Files.DeleteDirectory(*Root,false,true); AddError(TEXT("Fixture directory failed")); return false;
 }
 struct FCleanup { FString Path; ~FCleanup(){IFileManager::Get().DeleteDirectory(*Path,false,true);} } Cleanup{Root};
 if (!FFileHelper::SaveStringToFile(TEXT("fixture"),*FPaths::Combine(A,TEXT("frame.ply")))) return false;
 auto* Model=NewObject<USplatLibraryModel>();
 Model->Initialize(Root,false); // no real user preference mutations
 TestEqual(TEXT("Two immediate child folders"),Model->GetEntries().Num(),2);
 TestEqual(TEXT("Natural folder order"),Model->GetSelectedPath(),A);
 TestTrue(TEXT("Direct PLY asset"),Model->HasDirectPly(A));
 TestFalse(TEXT("Empty folder not an asset"),Model->HasDirectPly(B));
 FString Error;
 TestTrue(TEXT("Favorite selected folder"),Model->ToggleFavorite(Error));
 TestTrue(TEXT("Favorite present"),Model->IsFavorite(A));
 Model->MoveSelection(100);
 TestEqual(TEXT("Selection clamped"),Model->GetSelectedPath(),B);
 Model->SetFavoritesView(true);
 TestEqual(TEXT("Favorites list"),Model->GetEntries().Num(),1);
 TestEqual(TEXT("Favorite selected"),Model->GetSelectedPath(),A);
 TestTrue(TEXT("Remove favorite"),Model->ToggleFavorite(Error));
 TestFalse(TEXT("Favorite removed"),Model->IsFavorite(A));
 TestEqual(TEXT("Empty selection"),Model->GetSelection(),INDEX_NONE);
 Model->SetFavoritesView(false);
 TestTrue(TEXT("Navigate child"),Model->Navigate(A,Error));
 TestEqual(TEXT("No direct child folders"),Model->GetEntries().Num(),0);
 TestTrue(TEXT("Return to parent"),Model->GoParent(Error));
 TestEqual(TEXT("Parent reselects child"),Model->GetSelectedPath(),A);
 TestFalse(TEXT("Reject missing folder"),Model->Navigate(FPaths::Combine(Root,TEXT("missing")),Error));
 TestEqual(TEXT("Invalid navigation preserves selection"),Model->GetSelectedPath(),A);
 return true;
}
#endif
