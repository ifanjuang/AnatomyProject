#include "SplatPreviewDecode.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Misc/Paths.h"
#include "Misc/FileHelper.h"
#include "HAL/FileManager.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Modules/ModuleManager.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatPreviewDecodeTest,"Splatviewer.Library.PreviewDecode",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FSplatPreviewDecodeTest::RunTest(const FString& Parameters) {
 const FString Dir=FPaths::Combine(FPaths::ProjectSavedDir(),TEXT("PreviewTests"),FGuid::NewGuid().ToString(EGuidFormats::Digits));
 if (!IFileManager::Get().MakeDirectory(*Dir,true)) return false;
 struct FCleanup { FString Path; ~FCleanup(){IFileManager::Get().DeleteDirectory(*Path,false,true);} } Cleanup{Dir};
 auto* Module=FModuleManager::LoadModulePtr<IImageWrapperModule>(TEXT("ImageWrapper"));
 if (!Module) return false;
 const FString Path=FPaths::Combine(Dir,TEXT("preview.jpg"));
 auto WriteJPEG=[&](int32 W,int32 H) {
  TArray<uint8> Raw;
  Raw.Init(127,W*H*4);
  auto Wrapper=Module->CreateImageWrapper(EImageFormat::JPEG);
  if (!Wrapper || !Wrapper->SetRaw(Raw.GetData(),Raw.Num(),W,H,ERGBFormat::BGRA,8)) return false;
  const auto& Encoded=Wrapper->GetCompressed(85);
  return FFileHelper::SaveArrayToFile(Encoded,*Path);
 };
 if (!WriteJPEG(32,16)) return false;
 const auto Original=FSplatPreviewRevision::Inspect(Path);
 const auto Pixels=DecodeSplatPreview(Original,*Module);
 TestTrue(TEXT("Valid bounded thumbnail"),Pixels.IsValid() && Pixels.Width==32 && Pixels.Height==16);
 if (!WriteJPEG(1025,16)) return false;
 TestFalse(TEXT("Reject oversized decoded dimensions"),DecodeSplatPreview(FSplatPreviewRevision::Inspect(Path),*Module).IsValid());
 TArray<uint8> Bad={0,1,2,3};
 if (!FFileHelper::SaveArrayToFile(Bad,*Path)) return false;
 TestFalse(TEXT("Reject invalid JPEG"),DecodeSplatPreview(FSplatPreviewRevision::Inspect(Path),*Module).IsValid());
 TestFalse(TEXT("Reject stale revision"),DecodeSplatPreview(Original,*Module).IsValid());
 TestFalse(TEXT("Reject missing file"),DecodeSplatPreview(FSplatPreviewRevision::Inspect(FPaths::Combine(Dir,TEXT("missing.jpg"))),*Module).IsValid());
 return true;
}
#endif
