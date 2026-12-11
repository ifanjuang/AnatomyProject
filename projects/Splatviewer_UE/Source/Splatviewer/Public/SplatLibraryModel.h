#pragma once
#include "CoreMinimal.h"
#include "GameFramework/SaveGame.h"
#include "SplatFolderAsset.h"
#include "SplatLibraryModel.generated.h"

UCLASS()
class SPLATVIEWER_API USplatLibraryPreferences : public USaveGame {
 GENERATED_BODY()
public:
 UPROPERTY(SaveGame) TArray<FString> Favorites;
 UPROPERTY(SaveGame) FString LastDirectory;
};

// Shared navigation state for desktop and spatial VR views. No PLY decoding.
UCLASS(BlueprintType)
class SPLATVIEWER_API USplatLibraryModel : public UObject {
 GENERATED_BODY()
public:
 void Initialize(const FString& InitialDirectory,bool bSavePreferences=true);
 bool Navigate(const FString& Directory,FString& Error);
 bool GoParent(FString& Error);
 void MoveSelection(int32 Delta);
 void SetFavoritesView(bool bEnabled);
 bool ToggleFavorite(FString& Error);
 bool InspectSelection(FSplatFolderAsset& Asset,FString& Error) const;
 bool HasDirectPly(const FString& Path) const;
 FString GetSelectedPath() const;
 const TArray<FString>& GetEntries() const { return Entries; }
 const FString& GetDirectory() const { return Directory; }
 int32 GetSelection() const { return Selection; }
 bool IsFavoritesView() const { return bFavoritesView; }
 bool IsFavorite(const FString& Path) const;
private:
 void Refresh();
 bool Persist(FString& Error);
 UPROPERTY() TObjectPtr<USplatLibraryPreferences> Preferences;
 TArray<FString> Entries;
 FString Directory;
 int32 Selection=INDEX_NONE;
 bool bFavoritesView=false;
 bool bPersistPreferences=true;
};
