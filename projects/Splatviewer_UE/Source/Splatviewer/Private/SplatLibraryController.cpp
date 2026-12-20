#include "SplatLibraryController.h"
#include "SplatLibraryWidget.h"
#include "SplatAssetInspectorWidget.h"
#include "Blueprint/UserWidget.h"
#include "Layout/Anchors.h"
#include "SplatXRPawn.h"
#include "SplatLabGameMode.h"
#include "Components/InputComponent.h"
#include "Components/WidgetComponent.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"

void ASplatLibraryController::SetupInputComponent() {
 Super::SetupInputComponent();
 if (!InputComponent) return;
 InputComponent->BindAction(TEXT("LibraryToggle"),IE_Pressed,this,&ASplatLibraryController::ToggleLibrary).bConsumeInput=false;
 InputComponent->BindAction(TEXT("InspectorToggle"),IE_Pressed,this,&ASplatLibraryController::ToggleInspector).bConsumeInput=false;
 InputComponent->BindAction(TEXT("LibraryOpen"),IE_Pressed,this,&ASplatLibraryController::OpenSelection).bConsumeInput=false;
 InputComponent->BindAction(TEXT("ViewerPlayStop"),IE_Pressed,this,&ASplatLibraryController::PlayStop).bConsumeInput=false;
 InputComponent->BindAction(TEXT("LibraryFavorite"),IE_Pressed,this,&ASplatLibraryController::ToggleFavorite).bConsumeInput=false;
 InputComponent->BindAction(TEXT("LibraryFavoritesView"),IE_Pressed,this,&ASplatLibraryController::ToggleFavoritesView).bConsumeInput=false;
 InputComponent->BindAction(TEXT("LibraryOpenCurrent"),IE_Pressed,this,&ASplatLibraryController::OpenCurrent).bConsumeInput=false;
 InputComponent->BindAxis(TEXT("LibraryNavigate"),this,&ASplatLibraryController::NavigateAxis).bConsumeInput=false;
 InputComponent->BindAxis(TEXT("LibraryFrame"),this,&ASplatLibraryController::FrameAxis).bConsumeInput=false;
}

void ASplatLibraryController::ToggleLibrary() {
 if (!IsLocalController()) return;
 if (bLibraryOpen) { CloseLibrary(); CloseInspector(); return; }
 if (auto* Mode=GetWorld()->GetAuthGameMode<ASplatLabGameMode>()) Mode->StopPlayback();
 auto* XR=Cast<ASplatXRPawn>(GetPawn());
 if (!Library) {
  Library=CreateWidget<USplatLibraryWidget>(this,USplatLibraryWidget::StaticClass());
  if (!Library) return;
  FString Initial;
  FParse::Value(FCommandLine::Get(),TEXT("Library="),Initial);
  if (Initial.IsEmpty()) {
   if (const auto* Mode=GetWorld()->GetAuthGameMode<ASplatLabGameMode>()) {
    const FString Active=Mode->GetCurrentFolderAssetRef().Directory;
    if (!Active.IsEmpty()) Initial=FPaths::GetPath(Active);
   }
  }
  Library->InitializeLibrary(Initial,XR!=nullptr);
 }
 if (XR && !IsAnyPanelOpen()) {
  FRotator View; GetPlayerViewPoint(MenuOrigin,View); MenuYaw=FRotator(0,View.Yaw,0);
 }
 if (XR) {
  if (!CreateWorldPanel(Library,FVector2D(1100,760),PanelActor,Panel)) return;
 } else Library->AddToViewport(20);
 bLibraryOpen=true;
 // Default to the paired view. Inspector can then be hidden independently.
 if (!bInspectorOpen) OpenInspector();
 bInspectorFocused=false;
 UpdateMenuInput(); LayoutPanels();
 Library->RefreshView();
}

bool ASplatLibraryController::CreateWorldPanel(UUserWidget* Widget,const FVector2D& Size,TObjectPtr<AActor>& Host,TObjectPtr<UWidgetComponent>& Component) {
 if (!GetWorld() || !Widget) return false;
 Host=GetWorld()->SpawnActor<AActor>();
 if (!Host) return false;
 Component=NewObject<UWidgetComponent>(Host);
 Host->AddInstanceComponent(Component);
 Host->SetRootComponent(Component);
 Component->SetWidgetSpace(EWidgetSpace::World);
 Component->SetDrawSize(Size);
 Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);
 Component->SetWindowFocusable(false);
 Component->SetTwoSided(true);
 Component->RegisterComponent();
 Component->SetWidget(Widget);
 return true;
}

bool ASplatLibraryController::OpenInspector() {
 if (bInspectorOpen) return true;
 if (!IsLocalController() || !GetWorld()) return false;
 if (!Inspector) Inspector=CreateWidget<USplatAssetInspectorWidget>(this,USplatAssetInspectorWidget::StaticClass());
 if (!Inspector) return false;
 if (Cast<ASplatXRPawn>(GetPawn())) {
  if (!IsAnyPanelOpen()) { FRotator View; GetPlayerViewPoint(MenuOrigin,View); MenuYaw=FRotator(0,View.Yaw,0); }
  if (!CreateWorldPanel(Inspector,FVector2D(720,1000),InspectorActor,InspectorPanel)) return false;
 } else Inspector->AddToViewport(21);
 bInspectorOpen=true;
 bInspectorFocused=!bLibraryOpen;
 UpdateMenuInput(); LayoutPanels();
 Inspector->RefreshView();
 return true;
}
void ASplatLibraryController::ToggleInspector() {
 if (!IsLocalController()) return;
 if (bInspectorOpen) CloseInspector();
 else OpenInspector();
}
void ASplatLibraryController::LayoutPanels() {
 // World panels share the head-yaw captured when the menu opened. A gap
 // between them leaves the subject visible; toggling does not move the rig.
 if (Cast<ASplatXRPawn>(GetPawn())) {
  const FVector Forward=MenuYaw.Vector();
  const FVector Right=MenuYaw.RotateVector(FVector::RightVector);
  const FRotator Facing(0,MenuYaw.Yaw+180.,0);
  if (PanelActor) {
   PanelActor->SetActorLocationAndRotation(MenuOrigin+Forward*150.-Right*(bInspectorOpen?60.:0.),Facing);
   PanelActor->SetActorScale3D(FVector(bInspectorOpen?.08:.11));
  }
  if (InspectorActor) {
   InspectorActor->SetActorLocationAndRotation(MenuOrigin+Forward*150.+Right*(bLibraryOpen?60.:0.),Facing);
   InspectorActor->SetActorScale3D(FVector(.08));
  }
 } else {
  if (bLibraryOpen && Library) { Library->SetAnchorsInViewport(FAnchors(0.f,.04f,bInspectorOpen?.48f:.58f,.96f)); Library->SetDesiredSizeInViewport(FVector2D::ZeroVector); }
  if (bInspectorOpen && Inspector) { Inspector->SetAnchorsInViewport(FAnchors(.66f,.04f,1.f,.96f)); Inspector->SetDesiredSizeInViewport(FVector2D::ZeroVector); }
 }
 if (Inspector) Inspector->SetControllerFocus(bInspectorFocused);
}
void ASplatLibraryController::UpdateMenuInput() {
 const bool bOpen=IsAnyPanelOpen();
 bStickReady=false;
 if (bMenuInputActive==bOpen) return;
 bMenuInputActive=bOpen;
 if (auto* XR=Cast<ASplatXRPawn>(GetPawn())) XR->SetLocomotionBlocked(bOpen);
 else {
  if (bOpen) {
   bShowMouseCursor=true; SetInputMode(FInputModeGameAndUI());
   SetIgnoreMoveInput(true); SetIgnoreLookInput(true);
  } else {
   SetIgnoreMoveInput(false); SetIgnoreLookInput(false);
   bShowMouseCursor=false; SetInputMode(FInputModeGameOnly());
  }
 }
}
void ASplatLibraryController::CloseLibrary() {
 if (!bLibraryOpen) return;
 bLibraryOpen=false;
 if (Panel) { Panel->SetWidget(nullptr); Panel=nullptr; }
 if (PanelActor) { PanelActor->Destroy(); PanelActor=nullptr; }
 if (Library) Library->RemoveFromParent();
 bInspectorFocused=bInspectorOpen;
 UpdateMenuInput(); LayoutPanels();
}
void ASplatLibraryController::CloseInspector() {
 if (!bInspectorOpen) return;
 bInspectorOpen=false; bInspectorFocused=false;
 if (InspectorPanel) { InspectorPanel->SetWidget(nullptr); InspectorPanel=nullptr; }
 if (InspectorActor) { InspectorActor->Destroy(); InspectorActor=nullptr; }
 if (Inspector) Inspector->RemoveFromParent();
 UpdateMenuInput(); LayoutPanels();
}
void ASplatLibraryController::OpenSelection() {
 if (bInspectorOpen&&bInspectorFocused&&Inspector) Inspector->ActivateSelection();
 else if (bLibraryOpen&&Library) Library->OpenSelected();
}

void ASplatLibraryController::ParentFolder() { if (bLibraryOpen && Library) Library->Parent(); }
void ASplatLibraryController::ToggleFavorite() { if (bLibraryOpen && !bInspectorFocused && Library) Library->ToggleFavorite(); }
void ASplatLibraryController::ToggleFavoritesView() { if (bLibraryOpen && !bInspectorFocused && Library) Library->Favorites(); }
void ASplatLibraryController::OpenCurrent() {
 // Preserve library shortcut. Without the library, left-stick click opens/closes inspector.
 if (bLibraryOpen && !bInspectorFocused && Library) Library->OpenCurrent();
 else ToggleInspector();
}
void ASplatLibraryController::NavigateAxis(float V) { StickX=FMath::IsFinite(V)?V:0.f; }
void ASplatLibraryController::FrameAxis(float V) { StickY=FMath::IsFinite(V)?V:0.f; }

void ASplatLibraryController::PlayStop() {
 if (IsAnyPanelOpen()) {
  if (bLibraryOpen && !bInspectorOpen) { if (OpenInspector()) bInspectorFocused=true; }
  else if (bLibraryOpen && bInspectorOpen) bInspectorFocused=!bInspectorFocused;
  if (Inspector) Inspector->SetControllerFocus(bInspectorFocused);
  bStickReady=false;
  return;
 }
 if (auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr) {
  FString Error;
  if (!Mode->TogglePlayback(Error)) ReportFolderLoadResult(Error);
  else ReportFolderLoadResult(Mode->IsPlaying()?TEXT("Experimental playback started"):TEXT("Playback stopped"));
  if (!Error.IsEmpty()) UE_LOG(LogTemp,Warning,TEXT("%s"),*Error);
 }
}

void ASplatLibraryController::PlayerTick(float DeltaTime) {
 Super::PlayerTick(DeltaTime);
 auto* XR=Cast<ASplatXRPawn>(GetPawn());
 if (!XR || !IsLocalController()) return;
 if (FMath::Max(FMath::Abs(StickX),FMath::Abs(StickY))<.3f) { bStickReady=true; return; }
 if (!bStickReady || FMath::Max(FMath::Abs(StickX),FMath::Abs(StickY))<.7f) return;
 const bool bHorizontal=FMath::Abs(StickX)>=FMath::Abs(StickY);
 if (bInspectorOpen && bInspectorFocused && Inspector) {
  bStickReady=false;
  Inspector->MoveSelection(bHorizontal?(StickX>0?1:-1):(StickY>0?-1:1));
  return;
 }
 if (bLibraryOpen) {
  if (!Library) return;
  bStickReady=false;
  if (bHorizontal) { if (StickX>0) Library->Next(); else Library->Previous(); }
  else { if (StickY>0) Library->Parent(); else Library->EnterSelectedFolder(); }
  return;
 }
 if (!XR->CanUseSceneShortcuts()) { bStickReady=false; return; }
 auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr;
 if (!Mode) return;
 bStickReady=false;
 if (bHorizontal) {
  FString Error;
  if (!Mode->CycleSiblingAsset(StickX>0?1:-1,Error)) UE_LOG(LogTemp,Warning,TEXT("Asset cycle: %s"),*Error);
 } else {
  FTransform Placement; uint64 Id=0;
  if (!Mode->TryGetPlacement(Placement,Id)) return;
  const FVector S=Placement.GetScale3D();
  const double Factor=StickY>0?1.1:1./1.1;
  if (S.GetMin()*Factor>=.01 && S.GetMax()*Factor<=100.) {
   Placement.SetScale3D(S*Factor);
   Mode->ApplyPlacement(Placement);
  }
 }
}
void ASplatLibraryController::EndPlay(const EEndPlayReason::Type Reason) {
 CloseLibrary(); CloseInspector();
 Library=nullptr; Inspector=nullptr;
 Super::EndPlay(Reason);
}

void ASplatLibraryController::ReportFolderLoadResult(const FString& Message) {
 if (Library) Library->ReportFolderLoadResult(Message);
 if (Inspector) Inspector->RefreshView();
}
