#include "CoreMinimal.h"
#if WITH_DEV_AUTOMATION_TESTS && SPLATVIEWER_WITH_GUWINSTON
#include "GaussianSplatAsset.h"
#if defined(SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION)
#include "Misc/AutomationTest.h"
#include "Misc/Paths.h"
#include "Misc/FileHelper.h"
#include "HAL/FileManager.h"
#include "Async/Async.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FBoundedPlyPreparationTest,"Splatviewer.Streaming.BoundedPreparation",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FBoundedPlyPreparationTest::RunTest(const FString& Parameters) {
 const FString Dir=FPaths::Combine(FPaths::ProjectSavedDir(),TEXT("AsyncPlyTests"),FGuid::NewGuid().ToString(EGuidFormats::Digits));
 if (!IFileManager::Get().MakeDirectory(*Dir,true)) return false;
 struct FCleanup { FString Path; ~FCleanup(){IFileManager::Get().DeleteDirectory(*Path,false,true);} } Cleanup{Dir};
 const FString Properties=TEXT("property float x\nproperty float y\nproperty float z\nproperty float opacity\n")
  TEXT("property float f_dc_0\nproperty float f_dc_1\nproperty float f_dc_2\n")
  TEXT("property float scale_0\nproperty float scale_1\nproperty float scale_2\n")
  TEXT("property float rot_0\nproperty float rot_1\nproperty float rot_2\nproperty float rot_3\n");
 const TArray<float> Values={.1f,.2f,.3f,1.f,0.f,0.f,0.f,-5.f,-5.f,-5.f,1.f,0.f,0.f,0.f};
 auto Prepare=[&](const FString& Header,int32 PayloadBytes) {
  TArray<uint8> Bytes;
  FTCHARToUTF8 Encoded(*Header);
  Bytes.Append(reinterpret_cast<const uint8*>(Encoded.Get()),Encoded.Length());
  Bytes.Append(reinterpret_cast<const uint8*>(Values.GetData()),PayloadBytes);
  const FString Path=FPaths::Combine(Dir,TEXT("fixture.ply"));
  if (!FFileHelper::SaveArrayToFile(Bytes,*Path)) return TSharedPtr<FGaussianSplatCompressedData>();
  auto Future=Async(EAsyncExecution::Thread,[Path](){return UGaussianSplatAsset::PrepareLabPly(Path);});
  return Future.Get();
 };
 const FString Header=TEXT("ply\nformat binary_little_endian 1.0\nelement vertex 1\n")+Properties;
 const int32 Size=Values.Num()*sizeof(float);
 auto Valid=Prepare(Header+TEXT("end_header\n"),Size);
 TestTrue(TEXT("Valid bounded 3DGS payload"),Valid.IsValid() && Valid->IsValid() && Valid->SplatCount==1);
#if defined(SPLATVIEWER_GUWINSTON_BINDING_MAPPING)
 const FString MappedPath=FPaths::Combine(Dir,TEXT("fixture.ply"));
 TArray<int32> Mapping={99};
 auto MappedFuture=Async(EAsyncExecution::Thread,[MappedPath,&Mapping](){
  return UGaussianSplatAsset::PrepareLabPly(MappedPath,&Mapping);
 });
 auto Mapped=MappedFuture.Get();
 TestTrue(TEXT("Combined worker returns actual source mapping"),Mapped.IsValid() && Mapping.Num()==1 && Mapping[0]==0);
 auto InvalidFuture=Async(EAsyncExecution::Thread,[Dir,&Mapping](){
  return UGaussianSplatAsset::PrepareLabPly(FPaths::Combine(Dir,TEXT("missing.ply")),&Mapping);
 });
 TestFalse(TEXT("Failed worker does not return a payload"),InvalidFuture.Get().IsValid());
 TestTrue(TEXT("Failed worker clears stale mapping"),Mapping.IsEmpty());
#endif
 auto Metadata=Prepare(Header+TEXT("element intrinsic 1\nproperty float value\nend_header\n"),Size);
 // Only vertex bytes are consumed; trailing metadata is not interpreted.
 TestTrue(TEXT("Trailing metadata does not corrupt vertex stride"),Metadata.IsValid() && Metadata->IsValid());
 TestFalse(TEXT("Truncated vertex rejected"),Prepare(Header+TEXT("end_header\n"),Size-4).IsValid());
 TestFalse(TEXT("Excessive count rejected"),Prepare(Header.Replace(TEXT("vertex 1"),TEXT("vertex 3000001"))+TEXT("end_header\n"),Size).IsValid());
 TestFalse(TEXT("Big endian rejected"),Prepare(Header.Replace(TEXT("little_endian"),TEXT("big_endian"))+TEXT("end_header\n"),Size).IsValid());
 TestFalse(TEXT("Missing property rejected"),Prepare(Header.Replace(TEXT("property float rot_0\n"),TEXT(""))+TEXT("end_header\n"),Size).IsValid());
 return true;
}
#endif
#endif
