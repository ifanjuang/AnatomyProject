#include "SplatLibraryWidget.h"
#include "SplatLibraryModel.h"
#include "SplatLabGameMode.h"
#include "SplatLibraryController.h"
#include "Blueprint/WidgetTree.h"
#include "Components/VerticalBox.h"
#include "Components/VerticalBoxSlot.h"
#include "Components/HorizontalBox.h"
#include "Components/HorizontalBoxSlot.h"
#include "Components/Border.h"
#include "Components/Image.h"
#include "Components/SizeBox.h"
#include "Components/ScaleBox.h"
#include "Engine/Texture2D.h"
#include "IImageWrapperModule.h"
#include "Modules/ModuleManager.h"
#include "Async/Async.h"
#include "Components/TextBlock.h"
#include "Components/Button.h"
#include "Components/EditableTextBox.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "Engine/World.h"

void USplatLibraryWidget::InitializeLibrary(const FString& InitialDirectory,bool bInVR) {
 bVR=bInVR;
 if (!Model) {
  Model=NewObject<USplatLibraryModel>(this);
  Model->Initialize(InitialDirectory);
 }
 RefreshView();
}

UButton* USplatLibraryWidget::AddButton(UVerticalBox* Box,const TCHAR* Label) {
 auto* Button=WidgetTree->ConstructWidget<UButton>();
 auto* Text=WidgetTree->ConstructWidget<UTextBlock>();
 Text->SetText(FText::FromString(Label));
 FSlateFontInfo Font=Text->GetFont(); Font.Size=20; Text->SetFont(Font);
 Button->AddChild(Text);
 Box->AddChildToVerticalBox(Button)->SetPadding(FMargin(2));
 return Button;
}

TSharedRef<SWidget> USplatLibraryWidget::RebuildWidget() {
 if (!WidgetTree) WidgetTree=NewObject<UWidgetTree>(this,TEXT("WidgetTree"));
 if (!WidgetTree->RootWidget) {
  auto* Root=WidgetTree->ConstructWidget<UBorder>();
  Root->SetBrushColor(FLinearColor(.025f,.03f,.045f,.98f));
  Root->SetPadding(FMargin(16));
  WidgetTree->RootWidget=Root;
  auto* Main=WidgetTree->ConstructWidget<UVerticalBox>();
  Root->SetContent(Main);
  auto AddText=[&](UVerticalBox* Box,int32 Size) {
   auto* T=WidgetTree->ConstructWidget<UTextBlock>();
   FSlateFontInfo F=T->GetFont(); F.Size=Size; T->SetFont(F);
   T->SetAutoWrapText(true);
   Box->AddChildToVerticalBox(T)->SetPadding(FMargin(3));
   return T;
  };
  AddText(Main,27)->SetText(FText::FromString(TEXT("Splatviewer | Library")));
  Location=AddText(Main,17);
  if (!bVR) {
   Address=WidgetTree->ConstructWidget<UEditableTextBox>();
   Address->SetHintText(FText::FromString(TEXT("Absolute folder path")));
   Main->AddChildToVerticalBox(Address);
   AddButton(Main,TEXT("Go to folder"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::NavigateAddress);
  }
  auto* Columns=WidgetTree->ConstructWidget<UHorizontalBox>();
  Main->AddChildToVerticalBox(Columns)->SetSize(FSlateChildSize(ESlateSizeRule::Fill));
  auto* Left=WidgetTree->ConstructWidget<UVerticalBox>();
  auto* Right=WidgetTree->ConstructWidget<UVerticalBox>();
  Columns->AddChildToHorizontalBox(Left)->SetSize(FSlateChildSize(ESlateSizeRule::Fill));
  Columns->AddChildToHorizontalBox(Right)->SetSize(FSlateChildSize(ESlateSizeRule::Fill));
  Listing=AddText(Left,20);
  auto* PreviewBox=WidgetTree->ConstructWidget<USizeBox>();
  PreviewBox->SetHeightOverride(144.f);
  auto* Fit=WidgetTree->ConstructWidget<UScaleBox>();
  Fit->SetStretch(EStretch::ScaleToFit);
  PreviewImage=WidgetTree->ConstructWidget<UImage>();
  PreviewImage->SetVisibility(ESlateVisibility::Collapsed);
  Fit->SetContent(PreviewImage);
  PreviewBox->SetContent(Fit);
  Right->AddChildToVerticalBox(PreviewBox);
  Details=AddText(Right,19);
  AddButton(Left,TEXT("Up"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::Previous);
  AddButton(Left,TEXT("Down"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::Next);
  AddButton(Left,TEXT("Parent"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::Parent);
  AddButton(Left,TEXT("Favorites / Folders"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::Favorites);
  AddButton(Right,TEXT("Open selection"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::OpenSelected);
  AddButton(Right,TEXT("Open current folder"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::OpenCurrent);
  AddButton(Right,TEXT("Add / remove favorite"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::ToggleFavorite);
  AddButton(Right,TEXT("Previous frame"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::PreviousFrame);
  AddButton(Right,TEXT("Next frame"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::NextFrame);
  if (!bVR) {
   AddButton(Right,TEXT("Play / Stop"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::TogglePlayback);
   AddButton(Right,TEXT("FPS +"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::IncreaseFPS);
   AddButton(Right,TEXT("FPS -"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::DecreaseFPS);
  }
  if (bVR) AddText(Main,16)->SetText(FText::FromString(TEXT("B: close | Right stick left/right: select | up: parent | down: enter folder | click: open | X: favorite | Y: favorites | Left stick click: open current")));
  Status=AddText(Main,16);
  AddButton(Main,TEXT("Cancel preparation"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::CancelPreparation);
  AddButton(Main,TEXT("Close"))->OnClicked.AddDynamic(this,&USplatLibraryWidget::ClosePanel);
 }
 RefreshView();
 return Super::RebuildWidget();
}

void USplatLibraryWidget::SetStatus(const FString& Message) {
 if (Status) Status->SetText(FText::FromString(Message));
}

void USplatLibraryWidget::RefreshView() {
 if (!Model || !Listing || !Details || !Location) return;
 Location->SetText(FText::FromString(Model->IsFavoritesView()?FString(TEXT("Favorites")):Model->GetDirectory()));
 const auto& Entries=Model->GetEntries();
 const int32 Selected=Model->GetSelection();
 const int32 Start=FMath::Max(0,Selected-3);
 FString Lines;
 for (int32 I=Start;I<FMath::Min(Start+7,Entries.Num());++I) {
  const FString Name=FPaths::GetCleanFilename(Entries[I]);
  Lines+=FString::Printf(TEXT("%s %s%s\n"),I==Selected?TEXT(">"):TEXT(" "),
        Model->IsFavorite(Entries[I])?TEXT("* "):TEXT(""),*Name);
 }
 if (Lines.IsEmpty()) Lines=TEXT("(No subfolders)");
 Listing->SetText(FText::FromString(Lines));
 FSplatFolderAsset Asset; FString Error;
 FString Info,Preview;
 const FString Path=Model->GetSelectedPath();
 if (Model->InspectSelection(Asset,Error)) {
  Preview=Asset.PreviewPath;
  Info=FString::Printf(TEXT("%s\n%d PLY | %s\nFPS: %s\nAppearance: %s\nPhysics: %s"),
   *FPaths::GetCleanFilename(Path),Asset.Frames.Num(),Asset.Frames.Num()>1?TEXT("Sequence"):TEXT("Static"),
   Asset.FPS>0?*FString::SanitizeFloat(Asset.FPS):TEXT("unspecified"),
   Asset.AppearanceCandidate.IsEmpty()?TEXT("absent"):TEXT("candidate"),
   Asset.PhysicsCandidate.IsEmpty()?TEXT("absent"):TEXT("candidate"));
 } else if (!Path.IsEmpty()) {
  Info=Model->HasDirectPly(Path)?Error:TEXT("Folder");
  if (!IFileManager::Get().DirectoryExists(*Path)) Info=TEXT("Folder unavailable");
 }
 if (const auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr) {
  const FSplatFolderAsset& Loaded=Mode->GetCurrentFolderAssetRef();
  if (Mode->GetCurrentFrameIndex()!=INDEX_NONE)
   Info+=FString::Printf(TEXT("\n\nSubmitted: %s\nFrame %d / %d"),*FPaths::GetCleanFilename(Loaded.Directory),
      Mode->GetCurrentFrameIndex()+1,Loaded.Frames.Num());
  Info+=FString::Printf(TEXT("\nTarget FPS: %.2f | CPU cache: %.1f MiB"),Mode->GetPlaybackFPS(),Mode->GetPreparedCacheBytes()/(1024.*1024.));
 }
 Details->SetText(FText::FromString(Info));
 SetPreviewPath(Preview);
}

void USplatLibraryWidget::Previous() { if (Model) { Model->MoveSelection(-1); RefreshView(); } }
void USplatLibraryWidget::Next() { if (Model) { Model->MoveSelection(1); RefreshView(); } }
void USplatLibraryWidget::Parent() { if (Model) { FString E; Model->GoParent(E); SetStatus(E); RefreshView(); } }
void USplatLibraryWidget::Favorites() { if (Model) { Model->SetFavoritesView(!Model->IsFavoritesView()); SetStatus(FString()); RefreshView(); } }
void USplatLibraryWidget::ToggleFavorite() { if (Model) { FString E; Model->ToggleFavorite(E); SetStatus(E); RefreshView(); } }
void USplatLibraryWidget::OpenSelected() { if (Model) OpenPath(Model->GetSelectedPath(),true); }
void USplatLibraryWidget::EnterSelectedFolder() {
 if (!Model) return;
 FString Error;
 Model->Navigate(Model->GetSelectedPath(),Error);
 SetStatus(Error); RefreshView();
}
void USplatLibraryWidget::OpenCurrent() { if (Model) OpenPath(Model->GetDirectory(),false); }
void USplatLibraryWidget::OpenPath(const FString& Path,bool bAllowNavigation) {
 if (Path.IsEmpty() || !Model) return;
 FString Error;
 if (bAllowNavigation && !Model->HasDirectPly(Path)) Model->Navigate(Path,Error);
 else if (auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr) {
  if (Mode->OpenAssetFolder(Path,Error)) Error=Mode->IsFolderLoadPending()?TEXT("Preparing PLY on CPU; previous asset retained"):TEXT("Import submitted (GPU readiness unverified)");
 } else Error=TEXT("Viewer unavailable");
 SetStatus(Error); RefreshView();
}

void USplatLibraryWidget::NavigateAddress() {
 if (!Model || !Address) return;
 FString Error;
 Model->Navigate(Address->GetText().ToString(),Error);
 SetStatus(Error); RefreshView();
}

void USplatLibraryWidget::StepFrame(int32 Delta) {
 auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr;
 if (!Mode) return;
 const auto& Asset=Mode->GetCurrentFolderAssetRef();
 if (Asset.Frames.IsEmpty()) return;
 const int32 Index=FMath::Clamp(Mode->GetCurrentFrameIndex()+Delta,0,Asset.Frames.Num()-1);
 FString Error;
 if (Mode->SelectAssetFrame(Index,Error)) Error=Mode->IsFolderLoadPending()?TEXT("Preparing frame on CPU"):TEXT("Frame submitted (GPU readiness unverified)");
 SetStatus(Error); RefreshView();
}
void USplatLibraryWidget::PreviousFrame() { StepFrame(-1); }
void USplatLibraryWidget::NextFrame() { StepFrame(1); }
void USplatLibraryWidget::ClosePanel() { if (auto* C=Cast<ASplatLibraryController>(GetOwningPlayer())) C->ToggleLibrary(); }

void USplatLibraryWidget::ReportFolderLoadResult(const FString& Message) { SetStatus(Message); RefreshView(); }
void USplatLibraryWidget::CancelPreparation() {
 if (auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr)
  if (Mode->CancelFolderLoad()) SetStatus(TEXT("Discard requested; draining CPU worker"));
}

void USplatLibraryWidget::TogglePlayback() {
 if (auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr) {
  FString Error;
  if (Mode->TogglePlayback(Error)) Error=Mode->IsPlaying()?TEXT("Experimental playback started"):TEXT("Playback stopped");
  SetStatus(Error); RefreshView();
 }
}
void USplatLibraryWidget::IncreaseFPS() {
 if (auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr) {
  Mode->SetPlaybackFPS(FMath::Min(240.,Mode->GetPlaybackFPS()+1.)); RefreshView();
 }
}
void USplatLibraryWidget::DecreaseFPS() {
 if (auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr) {
  Mode->SetPlaybackFPS(FMath::Max(1.,Mode->GetPlaybackFPS()-1.)); RefreshView();
 }
}

void USplatLibraryWidget::SetPreviewPath(const FString& Path) {
 const auto Revision=FSplatPreviewRevision::Inspect(Path);
 if (Revision==DesiredPreview) return;
 DesiredPreview=Revision;
 if (PreviewImage) {
  PreviewImage->SetBrushFromTexture(nullptr);
  PreviewImage->SetVisibility(ESlateVisibility::Collapsed);
 }
 PreviewTexture=nullptr;
 CompletedPreview=FSplatPreviewRevision{};
 PumpPreview();
}
void USplatLibraryWidget::PumpPreview() {
 check(IsInGameThread());
 if (!PreviewImage) return;
 if (PreviewFuture.IsValid()) {
  if (!PreviewFuture.IsReady()) return;
  auto Pixels=PreviewFuture.Get();
  PreviewFuture=TFuture<FSplatPreviewPixels>();
  if (ActivePreview==DesiredPreview) {
   CompletedPreview=ActivePreview; // don't retry a corrupt image on every tick
   if (Pixels.IsValid() && FSplatPreviewRevision::Inspect(ActivePreview.Path)==ActivePreview) {
    auto* Texture=UTexture2D::CreateTransient(Pixels.Width,Pixels.Height,PF_B8G8R8A8);
    if (Texture && Texture->GetPlatformData() && Texture->GetPlatformData()->Mips.Num()>0) {
     auto& Bulk=Texture->GetPlatformData()->Mips[0].BulkData;
     if (Bulk.GetBulkDataSize()==Pixels.BGRA.Num()) {
      void* Dest=Bulk.Lock(LOCK_READ_WRITE);
      if (Dest) FMemory::Memcpy(Dest,Pixels.BGRA.GetData(),Pixels.BGRA.Num());
      Bulk.Unlock();
      if (Dest) {
       Texture->SRGB=true;
       Texture->NeverStream=true;
       Texture->UpdateResource();
       PreviewTexture=Texture;
       PreviewImage->SetBrushFromTexture(PreviewTexture,true);
       PreviewImage->SetVisibility(ESlateVisibility::HitTestInvisible);
      }
     }
    }
   }
  }
 }
 if (!DesiredPreview.IsValid() || CompletedPreview==DesiredPreview) return;
 auto* Module=FModuleManager::LoadModulePtr<IImageWrapperModule>(TEXT("ImageWrapper"));
 if (!Module) { CompletedPreview=DesiredPreview; return; }
 ActivePreview=DesiredPreview;
 const auto Revision=ActivePreview;
 PreviewFuture=Async(EAsyncExecution::Thread,[Revision,Module](){
  return DecodeSplatPreview(Revision,*Module);
 });
}
void USplatLibraryWidget::NativeTick(const FGeometry& Geometry,float DeltaSeconds) {
 Super::NativeTick(Geometry,DeltaSeconds);
 PumpPreview();
}
void USplatLibraryWidget::BeginDestroy() {
 // No callback holds this widget; drain the single bounded worker before teardown.
 if (PreviewFuture.IsValid()) { PreviewFuture.Wait(); PreviewFuture=TFuture<FSplatPreviewPixels>(); }
 Super::BeginDestroy();
}
