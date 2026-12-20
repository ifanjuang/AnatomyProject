#pragma once
#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "SplatActiveAssetInfo.h"
#include "SplatAssetInspectorWidget.generated.h"

class UTextBlock;
class UButton;
class UVerticalBox;
class UScrollBox;

UCLASS()
class SPLATVIEWER_API USplatAssetInspectorWidget : public UUserWidget {
 GENERATED_BODY()
public:
 void RefreshView();
 void MoveSelection(int32 Delta);
 void ActivateSelection();
 void SetControllerFocus(bool bFocused);
protected:
 virtual TSharedRef<SWidget> RebuildWidget() override;
 virtual void NativeTick(const FGeometry& Geometry,float DeltaSeconds) override;
private:
 enum class EAction : uint8 { Previous, Next, Play, FpsDown, FpsUp, ScaleDown, ScaleUp, Cancel, Count };
 void Execute(EAction Action);
 void UpdateActions(const FSplatActiveAssetInfo& Info);
 UFUNCTION() void Previous();
 UFUNCTION() void Next();
 UFUNCTION() void Play();
 UFUNCTION() void FpsDown();
 UFUNCTION() void FpsUp();
 UFUNCTION() void ScaleDown();
 UFUNCTION() void ScaleUp();
 UFUNCTION() void Cancel();
 UFUNCTION() void Close();
 UPROPERTY() TObjectPtr<UTextBlock> AssetText;
 UPROPERTY() TObjectPtr<UTextBlock> StateText;
 UPROPERTY() TObjectPtr<UTextBlock> RenderingText;
 UPROPERTY() TObjectPtr<UTextBlock> MaterialText;
 UPROPERTY() TObjectPtr<UTextBlock> PerformanceText;
 UPROPERTY() TObjectPtr<UTextBlock> PlaybackText;
 UPROPERTY() TObjectPtr<UTextBlock> TransformText;
 UPROPERTY() TObjectPtr<UTextBlock> HelpText;
 UPROPERTY() TObjectPtr<UTextBlock> ActionStatus;
 UPROPERTY() TObjectPtr<UScrollBox> Scroll;
 UPROPERTY() TObjectPtr<UVerticalBox> PlaybackBox;
 UPROPERTY() TObjectPtr<UVerticalBox> TransformBox;
 UPROPERTY() TArray<TObjectPtr<UButton>> Buttons;
 UPROPERTY() TArray<TObjectPtr<UTextBlock>> Labels;
 TArray<bool> Enabled;
 int32 Selected=INDEX_NONE;
 bool bControllerFocus=false;
 float RefreshElapsed=0.f;
 FString LastPath;
};
