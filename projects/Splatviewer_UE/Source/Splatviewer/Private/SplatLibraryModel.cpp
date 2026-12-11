#include "SplatLibraryModel.h"
#include "HAL/FileManager.h"
#include "Misc/Paths.h"
#include "Kismet/GameplayStatics.h"

namespace {
 const FString Slot=TEXT("SplatLibraryV1");
 FString NormalDirectory(const FString& Path) {
  if (Path.IsEmpty()) return FString();
  FString P=FPaths::ConvertRelativePathToFull(Path);
  FPaths::NormalizeDirectoryName(P);
  FPaths::CollapseRelativeDirectories(P);
  // Preserve drive roots, including the slash required by Windows.
  if (P.Len()==2 && P[1]==TEXT(':')) P+=TEXT("/");
  return P;
 }
 bool SamePath(const FString& A,const FString& B) {
  return A.Equals(B,ESearchCase::IgnoreCase); // Win64 target
 }
}

void USplatLibraryModel::Initialize(const FString& InitialDirectory,bool bSavePreferences) {
 bPersistPreferences=bSavePreferences;
 Preferences=bSavePreferences?Cast<USplatLibraryPreferences>(UGameplayStatics::LoadGameFromSlot(Slot,0)):nullptr;
 if (!Preferences) Preferences=NewObject<USplatLibraryPreferences>(this);
 // Limit corrupt/old preference files and normalize paths. Stale favorites
 // remain removable; they never trigger an automatic import.
 TArray<FString> Clean;
 for (const FString& P:Preferences->Favorites) {
  const FString N=NormalDirectory(P);
  if (!N.IsEmpty() && !Clean.ContainsByPredicate([&](const FString& V){return SamePath(V,N);})) Clean.Add(N);
  if (Clean.Num()>=256) break;
 }
 Preferences->Favorites=MoveTemp(Clean);
 FString Error;
 if (!InitialDirectory.IsEmpty() && Navigate(InitialDirectory,Error)) return;
 if (!Preferences->LastDirectory.IsEmpty() && Navigate(Preferences->LastDirectory,Error)) return;
 Navigate(FPaths::ProjectSavedDir(),Error);
}

bool USplatLibraryModel::Navigate(const FString& In,FString& Error) {
 Error.Reset();
 const FString P=NormalDirectory(In);
 if (P.IsEmpty() || !IFileManager::Get().DirectoryExists(*P)) {
  Error=TEXT("Folder not found"); return false;
 }
 Directory=P;
 bFavoritesView=false;
 Selection=INDEX_NONE;
 Refresh();
 if (Preferences) { Preferences->LastDirectory=Directory; Persist(Error); }
 return true; // navigation remains successful even if preferences cannot be saved
}

bool USplatLibraryModel::GoParent(FString& Error) {
 if (bFavoritesView) { SetFavoritesView(false); Error.Reset(); return true; }
 const FString Parent=NormalDirectory(FPaths::GetPath(Directory));
 if (Parent.IsEmpty() || SamePath(Parent,Directory)) { Error=TEXT("Already at root"); return false; }
 const FString Old=Directory;
 if (!Navigate(Parent,Error)) return false;
 const int32 I=Entries.IndexOfByPredicate([&](const FString& V){return SamePath(V,Old);});
 if (I!=INDEX_NONE) Selection=I;
 return true;
}

void USplatLibraryModel::Refresh() {
 const FString Old=GetSelectedPath();
 Entries.Reset();
 if (bFavoritesView && Preferences) Entries=Preferences->Favorites;
 else if (!Directory.IsEmpty()) {
  TArray<FString> Names;
  IFileManager::Get().FindFiles(Names,*FPaths::Combine(Directory,TEXT("*")),false,true);
  Names.Sort([](const FString& A,const FString& B){return USplatFolderAssetLibrary::NaturalLess(A,B);});
  for (const FString& N:Names) {
   if (N.StartsWith(TEXT("."))) continue;
   Entries.Add(FPaths::Combine(Directory,N));
  }
 }
 Selection=Entries.IndexOfByPredicate([&](const FString& V){return SamePath(V,Old);});
 if (Selection==INDEX_NONE && !Entries.IsEmpty()) Selection=0;
}

void USplatLibraryModel::MoveSelection(int32 Delta) {
 if (Entries.IsEmpty()) { Selection=INDEX_NONE; return; }
 Selection=static_cast<int32>(FMath::Clamp<int64>(static_cast<int64>(Selection)+Delta,0,Entries.Num()-1));
}

void USplatLibraryModel::SetFavoritesView(bool bEnabled) {
 if (bFavoritesView==bEnabled) return;
 bFavoritesView=bEnabled; Selection=INDEX_NONE; Refresh();
}

FString USplatLibraryModel::GetSelectedPath() const {
 return Entries.IsValidIndex(Selection)?Entries[Selection]:FString();
}

bool USplatLibraryModel::IsFavorite(const FString& Path) const {
 const FString N=NormalDirectory(Path);
 return Preferences && Preferences->Favorites.ContainsByPredicate([&](const FString& V){return SamePath(V,N);});
}

bool USplatLibraryModel::ToggleFavorite(FString& Error) {
 Error.Reset();
 const FString P=NormalDirectory(GetSelectedPath().IsEmpty()?Directory:GetSelectedPath());
 if (!Preferences || P.IsEmpty()) { Error=TEXT("No folder selected"); return false; }
 const int32 I=Preferences->Favorites.IndexOfByPredicate([&](const FString& V){return SamePath(V,P);});
 if (I!=INDEX_NONE) Preferences->Favorites.RemoveAt(I);
 else {
  if (!IFileManager::Get().DirectoryExists(*P)) { Error=TEXT("Folder not found"); return false; }
  if (Preferences->Favorites.Num()>=256) { Error=TEXT("Favorite limit reached"); return false; }
  Preferences->Favorites.Add(P);
 }
 if (bFavoritesView) Refresh();
 return Persist(Error);
}

bool USplatLibraryModel::Persist(FString& Error) {
 if (!bPersistPreferences) return true;
 if (!UGameplayStatics::SaveGameToSlot(Preferences,Slot,0)) {
  Error=TEXT("Preferences not saved; changes retained for this session"); return false;
 }
 return true;
}

bool USplatLibraryModel::HasDirectPly(const FString& Path) const {
 if (Path.IsEmpty()) return false;
 TArray<FString> Files;
 IFileManager::Get().FindFiles(Files,*FPaths::Combine(Path,TEXT("*")),true,false);
 return Files.ContainsByPredicate([](const FString& V){return FPaths::GetExtension(V).Equals(TEXT("ply"),ESearchCase::IgnoreCase);});
}

bool USplatLibraryModel::InspectSelection(FSplatFolderAsset& Asset,FString& Error) const {
 return USplatFolderAssetLibrary::InspectAsset(GetSelectedPath(),Asset,Error);
}
