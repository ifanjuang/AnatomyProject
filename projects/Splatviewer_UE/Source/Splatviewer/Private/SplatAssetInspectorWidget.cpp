#include "SplatAssetInspectorWidget.h"
#include "SplatLabGameMode.h"
#include "SplatLibraryController.h"
#include "SplatXRPawn.h"
#include "Blueprint/WidgetTree.h"
#include "Components/Border.h"
#include "Components/Button.h"
#include "Components/ScrollBox.h"
#include "Components/TextBlock.h"
#include "Components/VerticalBox.h"
#include "Components/VerticalBoxSlot.h"
#include "Engine/World.h"
#include "Misc/Paths.h"

namespace {
constexpr const TCHAR* ActionNames[]={TEXT("Previous frame"),TEXT("Next frame"),TEXT("Play / pause"),TEXT("FPS -"),TEXT("FPS +"),TEXT("Scale -"),TEXT("Scale +"),TEXT("Cancel preparation")};
FString Bytes(int64 Count) { return Count<0?FString(TEXT("unknown")):FString::Printf(TEXT("%.1f MiB"),Count/(1024.*1024.)); }
const TCHAR* Kind(ESplatActiveRepresentation R) {
 switch(R) {
  case ESplatActiveRepresentation::StaticPly:return TEXT("Static Gaussian splat");
  case ESplatActiveRepresentation::PlySequence:return TEXT("PLY frame sequence");
  case ESplatActiveRepresentation::AppearanceSplat:return TEXT("Appearance / Gaussian splat");
  case ESplatActiveRepresentation::ObservedMesh:return TEXT("Observed mesh");
  default:return TEXT("No active asset");
 }
}
const TCHAR* State(ESplatLoadState S, ESplatActiveRepresentation R) {
 switch(S) {
  case ESplatLoadState::Submitted:return TEXT("Submitted (GPU readiness unverified)");
  case ESplatLoadState::Ready:return R==ESplatActiveRepresentation::ObservedMesh?TEXT("Mesh constructed"):TEXT("GPU ready");
  case ESplatLoadState::Loading:return TEXT("Loading");
  case ESplatLoadState::Failed:return TEXT("Failed");
  case ESplatLoadState::Cancelled:return TEXT("Cancelled");
  case ESplatLoadState::Unloading:return TEXT("Unloading");
  default:return TEXT("Idle");
 }
}
}
TSharedRef<SWidget> USplatAssetInspectorWidget::RebuildWidget() {
 if (!WidgetTree) WidgetTree=NewObject<UWidgetTree>(this,TEXT("WidgetTree"));
 if (!WidgetTree->RootWidget) {
  auto* Root=WidgetTree->ConstructWidget<UBorder>();
  Root->SetBrushColor(FLinearColor(.025f,.03f,.045f,.98f)); Root->SetPadding(FMargin(12));
  WidgetTree->RootWidget=Root;
  auto* Main=WidgetTree->ConstructWidget<UVerticalBox>(); Root->SetContent(Main);
  auto Text=[&](UVerticalBox* Box,int32 Size,const TCHAR* Value=TEXT("")) {
   auto* T=WidgetTree->ConstructWidget<UTextBlock>();
   auto Font=T->GetFont(); Font.Size=Size; T->SetFont(Font);
   T->SetAutoWrapText(true); T->SetText(FText::FromString(Value));
   Box->AddChildToVerticalBox(T)->SetPadding(FMargin(3)); return T;
  };
  Text(Main,26,TEXT("Active asset"));
  AssetText=Text(Main,20); StateText=Text(Main,17);
  HelpText=Text(Main,15);
  Scroll=WidgetTree->ConstructWidget<UScrollBox>();
  Main->AddChildToVerticalBox(Scroll)->SetSize(FSlateChildSize(ESlateSizeRule::Fill));
  auto* Body=WidgetTree->ConstructWidget<UVerticalBox>(); Scroll->AddChild(Body);
  auto Action=[&](UVerticalBox* Box,EAction A) {
   auto* B=WidgetTree->ConstructWidget<UButton>();
   auto* T=WidgetTree->ConstructWidget<UTextBlock>(); auto F=T->GetFont(); F.Size=19; T->SetFont(F);
   T->SetText(FText::FromString(ActionNames[static_cast<int32>(A)])); B->AddChild(T);
   Box->AddChildToVerticalBox(B)->SetPadding(FMargin(2));
   Buttons.Add(B); Labels.Add(T); return B;
  };
  PlaybackBox=WidgetTree->ConstructWidget<UVerticalBox>(); Body->AddChildToVerticalBox(PlaybackBox);
  Text(PlaybackBox,22,TEXT("Animation")); PlaybackText=Text(PlaybackBox,17);
  Action(PlaybackBox,EAction::Previous)->OnClicked.AddDynamic(this,&USplatAssetInspectorWidget::Previous);
  Action(PlaybackBox,EAction::Next)->OnClicked.AddDynamic(this,&USplatAssetInspectorWidget::Next);
  Action(PlaybackBox,EAction::Play)->OnClicked.AddDynamic(this,&USplatAssetInspectorWidget::Play);
  Action(PlaybackBox,EAction::FpsDown)->OnClicked.AddDynamic(this,&USplatAssetInspectorWidget::FpsDown);
  Action(PlaybackBox,EAction::FpsUp)->OnClicked.AddDynamic(this,&USplatAssetInspectorWidget::FpsUp);
  TransformBox=WidgetTree->ConstructWidget<UVerticalBox>(); Body->AddChildToVerticalBox(TransformBox);
  Text(TransformBox,22,TEXT("Transform")); TransformText=Text(TransformBox,17);
  Action(TransformBox,EAction::ScaleDown)->OnClicked.AddDynamic(this,&USplatAssetInspectorWidget::ScaleDown);
  Action(TransformBox,EAction::ScaleUp)->OnClicked.AddDynamic(this,&USplatAssetInspectorWidget::ScaleUp);
  Text(Body,22,TEXT("Rendering")); RenderingText=Text(Body,17);
  Text(Body,22,TEXT("Materials / Lighting")); MaterialText=Text(Body,17);
  Text(Body,22,TEXT("Performance")); PerformanceText=Text(Body,17);
  Action(Body,EAction::Cancel)->OnClicked.AddDynamic(this,&USplatAssetInspectorWidget::Cancel);
  ActionStatus=Text(Main,16);
  auto* CloseButton=WidgetTree->ConstructWidget<UButton>(); auto* CloseText=WidgetTree->ConstructWidget<UTextBlock>();
  CloseText->SetText(FText::FromString(TEXT("Hide inspector")));
  CloseButton->AddChild(CloseText); Main->AddChildToVerticalBox(CloseButton);
  CloseButton->OnClicked.AddDynamic(this,&USplatAssetInspectorWidget::Close);
 }
 RefreshView(); return Super::RebuildWidget();
}
void USplatAssetInspectorWidget::RefreshView() {
 if (!AssetText) return;
 auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr;
 const auto Info=Mode?Mode->GetActiveAssetInfo():FSplatActiveAssetInfo{};
 auto Set=[](UTextBlock* T,const FString& Value) { if (T->GetText().ToString()!=Value) T->SetText(FText::FromString(Value)); };
 if (LastPath!=Info.Path) { LastPath=Info.Path; Set(ActionStatus,FString()); }
 Set(AssetText,FString::Printf(TEXT("%s\n%s"),Kind(Info.Representation),*FPaths::GetCleanFilename(Info.Path)));
 FString S=State(Info.State,Info.Representation);
 if (Info.bPending) S+=TEXT("\nPreparing: ")+FPaths::GetCleanFilename(Info.PendingPath);
 if (!Info.Error.IsEmpty()) S+=TEXT("\n")+Info.Error;
 if (!Info.Warning.IsEmpty()) S+=TEXT("\n")+Info.Warning;
 Set(StateText,S);
 Set(HelpText,Cast<ASplatXRPawn>(GetOwningPlayerPawn())?(bControllerFocus?TEXT("Focused | Right stick: choose action | Click: apply | A: switch panel"):TEXT("A: select inspector")):TEXT("I: toggle inspector"));
 PlaybackBox->SetVisibility(Info.IsSequence()?ESlateVisibility::Visible:ESlateVisibility::Collapsed);
 Set(PlaybackText,FString::Printf(TEXT("Frame %d / %d | %.2f target FPS\n%s"),Info.FrameIndex+1,Info.FrameCount,Info.FPS,Info.bCanPlayback?(Info.bPlaying?TEXT("Playing"):TEXT("Paused")):TEXT("Playback requires patched -AsyncPly")));
 TransformBox->SetVisibility(Info.Representation!=ESplatActiveRepresentation::None?ESlateVisibility::Visible:ESlateVisibility::Collapsed);
 Set(TransformText,FString::Printf(TEXT("Display: %.3f / %.3f / %.3f\nSource scale metadata: %.6g"),Info.DisplayScale.X,Info.DisplayScale.Y,Info.DisplayScale.Z,Info.SourceScale));
 Set(RenderingText,Info.Representation==ESplatActiveRepresentation::None?FString(TEXT("Load an asset to inspect rendering.")):
  FString::Printf(TEXT("Unlit source | %s%s%s"),*Info.Backend,Info.GeometryEngine.IsEmpty()?TEXT(""):TEXT("\nGeometry: "),*Info.GeometryEngine));
 Set(MaterialText,FString::Printf(TEXT("Appearance: %s\nPhysics sidecar: %s\nPBR / HDRI / MetaHuman / SPTEX: not connected\nPhysics: inactive"),Info.Representation==ESplatActiveRepresentation::AppearanceSplat||Info.Representation==ESplatActiveRepresentation::ObservedMesh?TEXT("active .sapp"):Info.bAppearanceCandidate?TEXT("candidate (unbound)"):TEXT("not detected"),Info.bPhysicsCandidate?TEXT("candidate (unbound)"):TEXT("not detected")));
 const FString Count=Info.SplatCount<0?FString(TEXT("unknown")):FString::Printf(TEXT("%lld"),Info.SplatCount);
 Set(PerformanceText,FString::Printf(TEXT("Splats: %s\nCPU payload: %s | GPU: %s\nPrepared cache: %s\nDLAA / DLSS: unavailable"),*Count,*Bytes(Info.CpuBytes),*Bytes(Info.GpuBytes),*Bytes(Info.CacheBytes)));
 UpdateActions(Info);
}
void USplatAssetInspectorWidget::UpdateActions(const FSplatActiveAssetInfo& Info) {
 Enabled={Info.CanStepFrame(-1),Info.CanStepFrame(1),Info.bCanPlayback&&(!Info.bPending||Info.bPlaying),
  Info.IsSequence()&&!Info.bPending,Info.IsSequence()&&!Info.bPending,Info.bCanTransform,Info.bCanTransform,Info.bPending};
 if (!Enabled.IsValidIndex(Selected)) {
  Selected=SplatviewerUI::FirstEnabled(Enabled.GetData(),Enabled.Num());
 }
 for (int32 I=0;I<Buttons.Num();++I) {
  Buttons[I]->SetIsEnabled(Enabled.IsValidIndex(I)&&Enabled[I]);
  const FString Label=FString(bControllerFocus&&Selected==I?TEXT("> "):TEXT(""))+ActionNames[I];
  if (Labels[I]->GetText().ToString()!=Label) Labels[I]->SetText(FText::FromString(Label));
 }
}
void USplatAssetInspectorWidget::SetControllerFocus(bool Value) { bControllerFocus=Value; RefreshView(); }
void USplatAssetInspectorWidget::MoveSelection(int32 Delta) {
 RefreshView();
 if (!bControllerFocus || Enabled.IsEmpty() || Selected==INDEX_NONE || (Delta!=1&&Delta!=-1)) return;
 Selected=SplatviewerUI::NextEnabled(Enabled.GetData(),Enabled.Num(),Selected,Delta);
 RefreshView();
 if (Scroll&&Buttons.IsValidIndex(Selected)) Scroll->ScrollWidgetIntoView(Buttons[Selected],false);
}
void USplatAssetInspectorWidget::ActivateSelection() {
 const int32 Requested=Selected;
 RefreshView();
 // A pending load must never turn a click on one action into a different action.
 if (SplatviewerUI::CanActivate(Enabled.GetData(),Enabled.Num(),Requested,Selected,bControllerFocus))
  Execute(static_cast<EAction>(Requested));
}
void USplatAssetInspectorWidget::Execute(EAction A) {
 auto* Mode=GetWorld()?GetWorld()->GetAuthGameMode<ASplatLabGameMode>():nullptr;
 if (!Mode) return;
 const auto Info=Mode->GetActiveAssetInfo();
 FString Error;
 switch(A) {
  case EAction::Previous: case EAction::Next: {
   const int32 Delta=A==EAction::Previous?-1:1;
   if (Info.CanStepFrame(Delta)) Mode->SelectAssetFrame(Info.FrameIndex+Delta,Error);
   break;
  }
  case EAction::Play: if (Info.bCanPlayback&&(!Info.bPending||Info.bPlaying)) Mode->TogglePlayback(Error); break;
  case EAction::FpsDown: case EAction::FpsUp:
   if (Info.IsSequence()&&!Info.bPending) Mode->SetPlaybackFPS(FMath::Clamp(Info.FPS+(A==EAction::FpsUp?1.:-1.),1.,240.));
   break;
  case EAction::ScaleDown: case EAction::ScaleUp:
   if (!Mode->AdjustActiveScale(A==EAction::ScaleUp?1.1:1./1.1)) Error=TEXT("Scale unavailable or out of range");
   break;
  case EAction::Cancel: if (Info.bPending) Mode->CancelFolderLoad(); break;
  default: break;
 }
 RefreshView();
 if (ActionStatus) ActionStatus->SetText(FText::FromString(Error));
}
void USplatAssetInspectorWidget::Previous(){Execute(EAction::Previous);}
void USplatAssetInspectorWidget::Next(){Execute(EAction::Next);}
void USplatAssetInspectorWidget::Play(){Execute(EAction::Play);}
void USplatAssetInspectorWidget::FpsDown(){Execute(EAction::FpsDown);}
void USplatAssetInspectorWidget::FpsUp(){Execute(EAction::FpsUp);}
void USplatAssetInspectorWidget::ScaleDown(){Execute(EAction::ScaleDown);}
void USplatAssetInspectorWidget::ScaleUp(){Execute(EAction::ScaleUp);}
void USplatAssetInspectorWidget::Cancel(){Execute(EAction::Cancel);}
void USplatAssetInspectorWidget::Close(){if(auto* C=Cast<ASplatLibraryController>(GetOwningPlayer())) C->ToggleInspector();}
void USplatAssetInspectorWidget::NativeTick(const FGeometry& Geometry,float DeltaSeconds) {
 Super::NativeTick(Geometry,DeltaSeconds);
 RefreshElapsed+=FMath::Max(0.f,DeltaSeconds);
 if (RefreshElapsed>=.15f) { RefreshElapsed=0.f; RefreshView(); }
}
