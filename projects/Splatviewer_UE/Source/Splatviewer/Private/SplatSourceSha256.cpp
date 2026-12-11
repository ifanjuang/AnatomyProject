#include "SplatSourceSha256.h"
#include "HAL/FileManager.h"
#include "Serialization/Archive.h"
#if PLATFORM_WINDOWS
#include "Windows/WindowsHWrapper.h"
#include "Windows/AllowWindowsPlatformTypes.h"
#include <bcrypt.h>
#include "Windows/HideWindowsPlatformTypes.h"
#endif

bool SplatSourceSha256(const FString& Path,int64 ExpectedSize,FString& Out) {
 Out.Reset();
#if PLATFORM_WINDOWS
 // Bound diagnostic input to the existing import limit, but stream in blocks.
 if (ExpectedSize<=0 || ExpectedSize>=MAX_int32) return false;
 TUniquePtr<FArchive> R(IFileManager::Get().CreateFileReader(*Path,FILEREAD_Silent));
 if (!R || R->TotalSize()!=ExpectedSize) return false;
 BCRYPT_ALG_HANDLE Algorithm=nullptr;
 if (BCryptOpenAlgorithmProvider(&Algorithm,BCRYPT_SHA256_ALGORITHM,nullptr,0)<0) return false;
 BCRYPT_HASH_HANDLE Hash=nullptr;
 bool bOK=BCryptCreateHash(Algorithm,&Hash,nullptr,0,nullptr,0,0)>=0;
 if (bOK) {
  TArray<uint8> Buffer;
  Buffer.SetNumUninitialized(1024*1024);
  int64 Remaining=ExpectedSize;
  while (bOK && Remaining>0) {
   const int64 Count=FMath::Min<int64>(Remaining,Buffer.Num());
   R->Serialize(Buffer.GetData(),Count);
   bOK=!R->IsError() && BCryptHashData(Hash,Buffer.GetData(),static_cast<unsigned long>(Count),0)>=0;
   Remaining-=Count;
  }
  uint8 Digest[32]{};
  bOK=bOK && R->Tell()==ExpectedSize &&
      BCryptFinishHash(Hash,Digest,static_cast<unsigned long>(sizeof(Digest)),0)>=0;
  if (bOK) Out=BytesToHexLower(Digest,32);
 }
 if (Hash) BCryptDestroyHash(Hash);
 BCryptCloseAlgorithmProvider(Algorithm,0);
 return bOK;
#else
 return false;
#endif
}

#if WITH_DEV_AUTOMATION_TESTS && PLATFORM_WINDOWS
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Guid.h"
#include "Misc/Paths.h"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSplatSourceSha256Test,"Splatviewer.Bindings.Win64SourceSHA256",
 EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FSplatSourceSha256Test::RunTest(const FString& Parameters) {
 const FString Path=FPaths::Combine(FPaths::ProjectSavedDir(),FGuid::NewGuid().ToString(EGuidFormats::Digits)+TEXT(".sha-test"));
 const TArray<uint8> Bytes={97,98,99};
 FString Digest;
 TestTrue(TEXT("Write fixture"),FFileHelper::SaveArrayToFile(Bytes,*Path));
 TestTrue(TEXT("Compute source SHA-256"),SplatSourceSha256(Path,3,Digest));
 TestEqual(TEXT("Known SHA-256 abc"),Digest,FString(TEXT("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")));
 TestFalse(TEXT("Wrong length rejected"),SplatSourceSha256(Path,2,Digest));
 TestTrue(TEXT("Failed hash clears output"),Digest.IsEmpty());
 IFileManager::Get().Delete(*Path,false,false,true);
 TestFalse(TEXT("Missing file rejected"),SplatSourceSha256(Path,3,Digest));
 return true;
}
#endif
