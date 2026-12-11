#pragma once
#include "CoreMinimal.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMemory.h"
#include "Hash/Blake3.h"
#include "Misc/Guid.h"
#include "Misc/Paths.h"
#include "Misc/ScopeLock.h"
#include "Serialization/Archive.h"

// Opaque content-addressed cache. Only generated files in a private,
// versioned namespace are eligible for eviction. No source-file writes.
struct FSplatPreparedDiskCache {
 static constexpr int64 MaxPayload=256ll*1024*1024;
 static constexpr int64 MaxSource=512ll*1024*1024;
 static constexpr int64 HeaderBytes=128;
 static bool ValidKey(const FString& Key) {
  if (Key.Len()!=64) return false;
  for (TCHAR C:Key) if (!((C>=TEXT('0') && C<=TEXT('9')) || (C>=TEXT('a') && C<=TEXT('f')))) return false;
  return true;
 }
 static FString Digest(const TArray<uint8>& Data) {
  if (Data.IsEmpty()) return FString();
  return LexToString(FBlake3::HashBuffer(Data.GetData(),uint64(Data.Num()))).ToLower();
 }
 static bool MemoryAllows(int64 Bytes) {
  return Bytes>0 && uint64(Bytes)<=FPlatformMemory::GetStats().AvailablePhysical/8;
 }
 static FString SourceKey(const FString& Path,int64 ExpectedSize) {
  if (ExpectedSize<=0 || ExpectedSize>MaxSource || !MemoryAllows(1024*1024)) return FString();
  TUniquePtr<FArchive> R(IFileManager::Get().CreateFileReader(*Path));
  if (!R || R->TotalSize()!=ExpectedSize) return FString();
  TArray<uint8> Bytes;
  Bytes.SetNumUninitialized(1024*1024);
  FBlake3 Hash;
  int64 Remaining=ExpectedSize;
  while (Remaining>0) {
   const int64 Count=FMath::Min<int64>(Remaining,Bytes.Num());
   R->Serialize(Bytes.GetData(),Count);
   if (R->IsError()) return FString();
   Hash.Update(Bytes.GetData(),uint64(Count));
   Remaining-=Count;
  }
  if (R->Tell()!=ExpectedSize) return FString();
  return LexToString(Hash.Finalize()).ToLower();
 }
 static FCriticalSection& Mutex() { static FCriticalSection Lock; return Lock; }
 static FString EntryPath(const FString& Root,const FString& Key) { return FPaths::Combine(Root,Key+TEXT(".spc")); }
 static bool Load(const FString& Root,const FString& Key,int64 Budget,TArray<uint8>& Out) {
  Out.Reset();
  if (!ValidKey(Key) || Budget<=HeaderBytes) return false;
  FScopeLock Guard(&Mutex());
  auto& FM=IFileManager::Get();
  const FString Path=EntryPath(Root,Key);
  if (FM.IsSymlink(*Path)) return false;
  TUniquePtr<FArchive> R(FM.CreateFileReader(*Path,FILEREAD_Silent));
  if (!R) return false;
  const int64 Size=R->TotalSize();
  if (Size<=HeaderBytes || Size>MaxPayload+HeaderBytes || Size>Budget || !MemoryAllows(Size*2)) return false;
  ANSICHAR Header[128];
  R->Serialize(Header,HeaderBytes);
  if (R->IsError() || FMemory::Memcmp(Header,TCHAR_TO_ANSI(*Key),64)!=0) return false;
  Out.SetNumUninitialized(int32(Size-HeaderBytes));
  R->Serialize(Out.GetData(),Out.Num());
  if (R->IsError() || R->Tell()!=Size) { Out.Reset(); return false; }
  const FString Hash=Digest(Out);
  if (!ValidKey(Hash) || FMemory::Memcmp(Header+64,TCHAR_TO_ANSI(*Hash),64)!=0) {
   Out.Reset(); return false;
  }
  R.Reset();
  FM.SetTimeStamp(*Path,FDateTime::UtcNow());
  return true;
 }
 static bool Store(const FString& Root,const FString& Key,int64 Budget,const TArray<uint8>& Bytes) {
  const int64 Needed=int64(Bytes.Num())+HeaderBytes;
  if (!ValidKey(Key) || Bytes.IsEmpty() || Bytes.Num()>MaxPayload || Needed>Budget) return false;
  const FString Hash=Digest(Bytes);
  if (!ValidKey(Hash)) return false;
  FScopeLock Guard(&Mutex());
  auto& FM=IFileManager::Get();
  if (!FM.MakeDirectory(*Root,true) && !FM.DirectoryExists(*Root)) return false;
  const FString Final=EntryPath(Root,Key);
  if (FM.IsSymlink(*Final)) return false;
  struct FEntry { FString Path; int64 Size; FDateTime Stamp; };
  TArray<FString> Names;
  FM.FindFiles(Names,*FPaths::Combine(Root,TEXT("*.spc")),true,false);
  if (Names.Num()>4096) return false;
  TArray<FEntry> Entries;
  int64 Used=0;
  for (const FString& Name:Names) {
   if (!ValidKey(FPaths::GetBaseFilename(Name))) continue;
   const FString Path=FPaths::Combine(Root,Name);
   if (Path.Equals(Final,ESearchCase::IgnoreCase) || FM.IsSymlink(*Path)) continue;
   const int64 Size=FM.FileSize(*Path);
   if (Size<=0) continue;
   if (Size>MAX_int64-Used) return false;
   Used+=Size;
   Entries.Add({Path,Size,FM.GetTimeStamp(*Path)});
  }
  // Write before eviction. A failed write never destroys a valid cache entry.
  const FString Temp=FPaths::Combine(Root,FGuid::NewGuid().ToString(EGuidFormats::Digits)+TEXT(".tmp"));
  TUniquePtr<FArchive> W(FM.CreateFileWriter(*Temp,FILEWRITE_NoReplaceExisting|FILEWRITE_Silent));
  if (!W) return false;
  ANSICHAR Header[128];
  FMemory::Memcpy(Header,TCHAR_TO_ANSI(*Key),64);
  FMemory::Memcpy(Header+64,TCHAR_TO_ANSI(*Hash),64);
  W->Serialize(Header,HeaderBytes);
  W->Serialize(const_cast<uint8*>(Bytes.GetData()),Bytes.Num());
  const bool bWrote=!W->IsError() && W->Tell()==Needed && W->Close();
  W.Reset();
  if (!bWrote) { FM.Delete(*Temp,false,false,true); return false; }
  Entries.Sort([](const FEntry& A,const FEntry& B){return A.Stamp==B.Stamp?A.Path<B.Path:A.Stamp<B.Stamp;});
  for (const FEntry& E:Entries) {
   if (Used<=Budget-Needed) break;
   if (FM.Delete(*E.Path,false,false,true)) Used-=E.Size;
  }
  const bool bPublished=Used<=Budget-Needed && FM.Move(*Final,*Temp,true,false,false,true);
  if (!bPublished) FM.Delete(*Temp,false,false,true);
  return bPublished;
 }
};
