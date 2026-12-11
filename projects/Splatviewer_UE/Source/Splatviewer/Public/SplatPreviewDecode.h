#pragma once
#include "CoreMinimal.h"
class IImageWrapperModule;

// Plain CPU data only. Only one thumbnail is decoded at a time by the widget.
struct FSplatPreviewRevision {
 FString Path;
 int64 Size=-1;
 FDateTime Stamp;
 bool operator==(const FSplatPreviewRevision& Other) const {
  return Path==Other.Path && Size==Other.Size && Stamp==Other.Stamp;
 }
 bool IsValid() const { return !Path.IsEmpty() && Size>0 && Size<=2ll*1024*1024; }
 static FSplatPreviewRevision Inspect(const FString& Path);
};
struct FSplatPreviewPixels {
 int32 Width=0,Height=0;
 TArray64<uint8> BGRA;
 bool IsValid() const { return Width>0 && Height>0 && Width<=1024 && Height<=1024 && BGRA.Num()==int64(Width)*Height*4; }
};
FSplatPreviewPixels DecodeSplatPreview(const FSplatPreviewRevision& Revision,IImageWrapperModule& Module);
