#pragma once
#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "SplatLibraryController.generated.h"

class USplatLibraryWidget;
class UWidgetComponent;
class AActor;

UCLASS()
class SPLATVIEWER_API ASplatLibraryController : public APlayerController {
 GENERATED_BODY()
public:
 void ToggleLibrary();
 bool IsLibraryOpen() const { return bLibraryOpen; }
 void ReportFolderLoadResult(const FString& Message);
protected:
 virtual void SetupInputComponent() override;
 virtual void PlayerTick(float DeltaTime) override;
 virtual void EndPlay(const EEndPlayReason::Type Reason) override;
private:
 void CloseLibrary();
 void OpenSelection();
 void ParentFolder();
 void ToggleFavorite();
 void ToggleFavoritesView();
 void OpenCurrent();
 void NavigateAxis(float V);
 void FrameAxis(float V);
 void PlayStop();
 float StickX=0,StickY=0;
 bool bStickReady=false;
 bool bLibraryOpen=false;

 UPROPERTY() TObjectPtr<USplatLibraryWidget> Library;
 UPROPERTY() TObjectPtr<AActor> PanelActor;
 UPROPERTY() TObjectPtr<UWidgetComponent> Panel;
};
