#include "SplatPreviewDecode.h"
#include "HAL/FileManager.h"
#include "Serialization/Archive.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"

FSplatPreviewRevision FSplatPreviewRevision::Inspect(const FString& Path) {
 FSplatPreviewRevision R;
 if (Path.IsEmpty()) return R;
 R.Path=Path;
 R.Size=IFileManager::Get().FileSize(*Path);
 R.Stamp=IFileManager::Get().GetTimeStamp(*Path);
 return R;
}
FSplatPreviewPixels DecodeSplatPreview(const FSplatPreviewRevision& Revision,IImageWrapperModule& Module) {
 if (!Revision.IsValid() || !(FSplatPreviewRevision::Inspect(Revision.Path)==Revision)) return {};
 TUniquePtr<FArchive> Reader(IFileManager::Get().CreateFileReader(*Revision.Path));
 if (!Reader || Reader->TotalSize()!=Revision.Size) return {};
 TArray64<uint8> Encoded;
 Encoded.SetNumUninitialized(Revision.Size);
 Reader->Serialize(Encoded.GetData(),Revision.Size);
 if (Reader->IsError() || Reader->Tell()!=Revision.Size) return {};
 Reader.Reset();
 if (!(FSplatPreviewRevision::Inspect(Revision.Path)==Revision)) return {};
 // The asset contract is preview.jpg, not arbitrary image data.
 auto Wrapper=Module.CreateImageWrapper(EImageFormat::JPEG);
 if (!Wrapper || !Wrapper->SetCompressed(Encoded.GetData(),Encoded.Num())) return {};
 const int64 W=Wrapper->GetWidth(),H=Wrapper->GetHeight();
 if (W<=0 || H<=0 || W>1024 || H>1024) return {};
 FSplatPreviewPixels P;
 P.Width=int32(W); P.Height=int32(H);
 if (!Wrapper->GetRaw(ERGBFormat::BGRA,8,P.BGRA) || !P.IsValid()) return {};
 return P;
}
