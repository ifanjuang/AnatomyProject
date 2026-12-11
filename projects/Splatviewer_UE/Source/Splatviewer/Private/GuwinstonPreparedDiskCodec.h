#pragma once
#include "SplatPreparedDiskCache.h"
#include "GaussianSplatAsset.h"
#include "Serialization/MemoryReader.h"
#include "Serialization/MemoryWriter.h"

// Version 1 is Win64 little-endian, pinned Guwinston packed render data only.
// Never serialize an UObject, raw struct, pointer, or allocator state.
struct FGuwinstonPreparedDiskCodec {
 using FPayload=FGaussianSplatCompressedData;
 static bool Layout(const FPayload& P,int64& Expected) {
  if (P.SplatCount<1 || P.SplatCount>3000000 || P.SHDegree<0 || P.SHDegree>3) return false;
  const int32 Coeff=(P.SHDegree+1)*(P.SHDegree+1)-1;
  const int32 Words=(Coeff*3+3)/4;
  if (P.SHCoefficientsPerChannel!=Coeff || P.SHPackedWordsPerSplat!=Words) return false;
  Expected=64+int64(P.SplatCount)*(22+4*Words)+4+(Coeff?1024:0)+int64(P.GetChunkCount())*32;
  return Expected<=FSplatPreparedDiskCache::MaxPayload;
 }
 template<class T> static bool Stream(FArchive& Ar,TArray<T>& A,int32 Count) {
  if (Count<0 || Ar.IsError()) return false;
  const int64 Bytes=int64(Count)*sizeof(T);
  if (Ar.IsLoading()) {
   if (Bytes>Ar.TotalSize()-Ar.Tell()) return false;
   A.SetNumUninitialized(Count);
  } else if (A.Num()!=Count) return false;
  if (Bytes) Ar.Serialize(A.GetData(),Bytes);
  return !Ar.IsError();
 }
 static void Vec(FArchive& Ar,FVector3f& V) { Ar<<V.X<<V.Y<<V.Z; }
 static bool Transfer(FArchive& Ar,FPayload& P) {
  static_assert(sizeof(FVector4f)==16 && sizeof(float)==4,"Cache format requires float32 vectors");
  Ar<<P.SplatCount<<P.SHDegree<<P.SHCoefficientsPerChannel<<P.SHPackedWordsPerSplat;
  int64 Expected=0;
  if (Ar.IsError() || !Layout(P,Expected) || (Ar.IsLoading() && Ar.TotalSize()!=Expected)) return false;
  Vec(Ar,P.BoundsMin); Vec(Ar,P.BoundsMax); Vec(Ar,P.ColorQuantMin); Vec(Ar,P.ColorQuantMax);
  const int32 N=P.SplatCount, Chunks=P.GetChunkCount();
  return Stream(Ar,P.PackedPositions,N*3) && Stream(Ar,P.PackedColors,N) &&
   Stream(Ar,P.PackedRotations,N) && Stream(Ar,P.PackedScales,N) &&
   Stream(Ar,P.PackedNormals,N) && Stream(Ar,P.PackedSHData,N*P.SHPackedWordsPerSplat) &&
   Stream(Ar,P.ScaleCodebook,1) && Stream(Ar,P.SHCodebook,P.SHDegree?256:0) &&
   Stream(Ar,P.ChunkPositionMins,Chunks) && Stream(Ar,P.ChunkPositionMaxs,Chunks) &&
   Ar.Tell()==Expected;
 }
 static bool Finite4(const FVector4f& V) {
  return FMath::IsFinite(V.X)&&FMath::IsFinite(V.Y)&&FMath::IsFinite(V.Z)&&FMath::IsFinite(V.W);
 }
 static bool Valid(const FPayload& P) {
  int64 Size=0;
  if (!Layout(P,Size) || !P.IsValid() || P.BoundsMin.ContainsNaN() || P.BoundsMax.ContainsNaN() ||
      P.ColorQuantMin.ContainsNaN() || P.ColorQuantMax.ContainsNaN() ||
      P.BoundsMin.X>P.BoundsMax.X || P.BoundsMin.Y>P.BoundsMax.Y || P.BoundsMin.Z>P.BoundsMax.Z) return false;
  for (float V:P.ScaleCodebook) if (!FMath::IsFinite(V)) return false;
  for (float V:P.SHCodebook) if (!FMath::IsFinite(V)) return false;
  for (int32 I=0;I<P.ChunkPositionMins.Num();++I) {
   const auto& A=P.ChunkPositionMins[I]; const auto& B=P.ChunkPositionMaxs[I];
   if (!Finite4(A) || !Finite4(B) || A.X>B.X || A.Y>B.Y || A.Z>B.Z) return false;
  }
  return true;
 }
 static bool Encode(FPayload& P,TArray<uint8>& Out) {
  Out.Reset();
  int64 Size=0;
  if (!Layout(P,Size) || !Valid(P) || !FSplatPreparedDiskCache::MemoryAllows(Size)) return false;
  FMemoryWriter W(Out,true);
  if (!Transfer(W,P)) { Out.Reset(); return false; }
  return true;
 }
 static TSharedPtr<FPayload> Decode(const TArray<uint8>& Bytes) {
  if (Bytes.Num()<64 || Bytes.Num()>FSplatPreparedDiskCache::MaxPayload ||
      !FSplatPreparedDiskCache::MemoryAllows(Bytes.Num())) return nullptr;
  auto P=MakeShared<FPayload>();
  FMemoryReader R(Bytes,true);
  if (!Transfer(R,*P) || !Valid(*P)) return nullptr;
  P->bLabImmutablePreparedPayload=true;
  return P;
 }
};
