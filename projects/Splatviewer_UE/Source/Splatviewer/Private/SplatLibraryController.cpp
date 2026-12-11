#include "SplatLibraryController.h"
#include "SplatLibraryWidget.h"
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
 if (bLibraryOpen) { CloseLibrary(); return; }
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
 if (XR) {
  FVector Eye; FRotator View;
  GetPlayerViewPoint(Eye,View);
  const FRotator Yaw(0,View.Yaw,0);
  const FVector Pos=Eye+Yaw.Vector()*150.0;
  PanelActor=GetWorld()->SpawnActor<AActor>();
  if (!PanelActor) return;
  Panel=NewObject<UWidgetComponent>(PanelActor,TEXT("LibraryPanel"));
  PanelActor->AddInstanceComponent(Panel);
  PanelActor->SetRootComponent(Panel);
  Panel->SetWidgetSpace(EWidgetSpace::World);
  Panel->SetDrawSize(FVector2D(1100,760));
  Panel->SetCollisionEnabled(ECollisionEnabled::NoCollision);
  Panel->SetWindowFocusable(false);
  Panel->SetTwoSided(true);
  Panel->RegisterComponent();
  Panel->SetWidget(Library);
  PanelActor->SetActorLocationAndRotation(Pos,FRotator(0,View.Yaw+180.,0));
  PanelActor->SetActorScale3D(FVector(.11));
  XR->SetLocomotionBlocked(true);
 } else {
  Library->AddToViewport(20);
  bShowMouseCursor=true;
  SetInputMode(FInputModeGameAndUI());
  SetIgnoreMoveInput(true);
  SetIgnoreLookInput(true);
 }
 bLibraryOpen=true;
 bStickReady=false; // require neutral after opening
 Library->RefreshView();
}

void ASplatLibraryController::CloseLibrary() {
 if (!bLibraryOpen) return;
 bLibraryOpen=false;
 if (auto* XR=Cast<ASplatXRPawn>(GetPawn())) XR->SetLocomotionBlocked(false);
 else {
  SetIgnoreMoveInput(false); SetIgnoreLookInput(false);
  bShowMouseCursor=false; SetInputMode(FInputModeGameOnly());
 }
 if (Panel) { Panel->SetWidget(nullptr); Panel=nullptr; }
 if (PanelActor) { PanelActor->Destroy(); PanelActor=nullptr; }
 if (Library) Library->RemoveFromParent();
 bStickReady=false;
}

void ASplatLibraryController::OpenSelection() { if (bLibraryOpen && Library) Library->OpenSelected(); }
void ASplatLibraryController::ParentFolder() { if (bLibraryOpen && Library) Library->Parent(); }
void ASplatLibraryController::ToggleFavorite() { if (bLibraryOpen && Library) Library->ToggleFavorite(); }
void ASplatLibraryController::ToggleFavoritesView() { if (bLibraryOpen && Library) Library->Favorites(); }
void ASplatLibraryController::OpenCurrent() { if (bLibraryOpen && Library) Library->OpenCurrent(); }
void ASplatLibraryController::NavigateAxis(float V) { StickX=FMath::IsFinite(V)?V:0.f; }
void ASplatLibraryController::FrameAxis(float V) { StickY=FMath::IsFinite(V)?V:0.f; }

void ASplatLibraryController::PlayStop() {
 if (bLibraryOpen) return;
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
 CloseLibrary();
 Library=nullptr;
 Super::EndPlay(Reason);
}

void ASplatLibraryController::ReportFolderLoadResult(const FString& Message) {
 if (Library) Library->ReportFolderLoadResult(Message);
}
