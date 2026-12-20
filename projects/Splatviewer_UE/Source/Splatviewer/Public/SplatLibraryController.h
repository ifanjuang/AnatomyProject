#pragma once
#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "SplatLibraryController.generated.h"

class USplatLibraryWidget;
class USplatAssetInspectorWidget;
class UUserWidget;
class UWidgetComponent;
class AActor;

UCLASS()
class SPLATVIEWER_API ASplatLibraryController : public APlayerController {
 GENERATED_BODY()
public:
 void ToggleLibrary();
 bool IsLibraryOpen() const { return bLibraryOpen; }
 bool IsAnyPanelOpen() const { return bLibraryOpen || bInspectorOpen; }
 void ToggleInspector();
 void HideLibrary() { CloseLibrary(); }
 void ReportFolderLoadResult(const FString& Message);
protected:
 virtual void SetupInputComponent() override;
 virtual void PlayerTick(float DeltaTime) override;
 virtual void EndPlay(const EEndPlayReason::Type Reason) override;
private:
 void CloseLibrary();
 void CloseInspector();
 bool OpenInspector();
 void UpdateMenuInput();
 void LayoutPanels();
 bool CreateWorldPanel(UUserWidget* Widget,const FVector2D& Size,TObjectPtr<AActor>& Host,TObjectPtr<UWidgetComponent>& Component);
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
 bool bInspectorOpen=false;
 bool bInspectorFocused=false;
 bool bMenuInputActive=false;
 FVector MenuOrigin=FVector::ZeroVector;
 FRotator MenuYaw=FRotator::ZeroRotator;

 UPROPERTY() TObjectPtr<USplatLibraryWidget> Library;
 UPROPERTY() TObjectPtr<AActor> PanelActor;
 UPROPERTY() TObjectPtr<UWidgetComponent> Panel;
 UPROPERTY() TObjectPtr<USplatAssetInspectorWidget> Inspector;
 UPROPERTY() TObjectPtr<AActor> InspectorActor;
 UPROPERTY() TObjectPtr<UWidgetComponent> InspectorPanel;
};
