"""Opt-in render-only async CPU preparation for the pinned Guwinston source.

No UObject calls on worker. No new quantizer. Existing synchronous import
keeps selection/shadow/serialization and diagnostic stats. Bounded fast path
accepts standard little-endian float32 3DGS vertex-first PLY only.
Use --with-binding-mapping to generate both features from pristine sources.
"""
import argparse
from pathlib import Path
from patch_guwinston_mapping import blob, replace_once

BASE=Path("Source/GaussianSplatting")
HEADER=BASE/"Public/GaussianSplatAsset.h"
ASSET=BASE/"Private/GaussianSplatAsset.cpp"
LOADER_H=BASE/"Private/GaussianSplatPlyLoader.h"
LOADER=BASE/"Private/GaussianSplatPlyLoader.cpp"
PIN={
    HEADER:"3c0891851a8f31c6ba9afcf2f11bf5e883ed7ffd",
    ASSET:"757aee8658f18d93b98c49ecc276a00edd80a41a",
    LOADER_H:"3849b0507ce9c12b6e684a2f74525beb36f17d22",
    LOADER:"72a3b1ff3dc71e73d47ddf2d925ab7cc32bff639",
}

# Strict preflight consumes the SAME byte array as the downstream decoder.
# In particular, never accept a header-declared count without checking data.
PREFLIGHT=b"""
// Render-only lab input limits. This is not a general PLY parser.
static bool LabValidateVertexLayout(const TArray64<uint8>& Bytes, int64& End, int32& Count, int32& Stride)
{
    End = 0; Count = 0; Stride = 0;
    const int64 Limit = FMath::Min<int64>(Bytes.Num(), 65536);
    int64 Start = 0;
    bool bMagic = false, bFormat = false, bVertex = false, bAfterVertex = false;
    TSet<FString> Props;
    for (int64 I = 0; I < Limit; ++I)
    {
        const uint8 C = Bytes[I];
        if (C != '\\n' && C != '\\r' && (C < 32 || C > 126)) return false;
        if (C != '\\n') continue;
        TArray<ANSICHAR> Line;
        Line.Append(reinterpret_cast<const ANSICHAR*>(Bytes.GetData()+Start), int32(I-Start));
        Line.Add(0);
        Start = I+1;
        FString Text = FString(ANSI_TO_TCHAR(Line.GetData())).TrimStartAndEnd();
        TArray<FString> Parts;
        Text.ParseIntoArray(Parts,TEXT(" "),true);
        if (!bMagic) { if (Text != TEXT("ply")) return false; bMagic=true; continue; }
        if (Parts.IsEmpty()) continue;
        if (Parts[0] == TEXT("comment") || Parts[0] == TEXT("obj_info"))
        {
            // The upstream parser searches the raw end_header substring.
            if (Text.Contains(TEXT("end_header"),ESearchCase::CaseSensitive)) return false;
            continue;
        }
        if (Parts[0] == TEXT("format"))
        {
            if (bFormat || bVertex || Text != TEXT("format binary_little_endian 1.0")) return false;
            bFormat=true; continue;
        }
        if (Parts[0] == TEXT("end_header"))
        {
            if (Parts.Num()!=1 || !bVertex || !bFormat) return false;
            End=I+1; break;
        }
        if (Parts[0] == TEXT("element"))
        {
            if (!bFormat || Parts.Num()!=3) return false;
            if (Parts[1] == TEXT("vertex"))
            {
                if (bVertex || bAfterVertex || Parts[2].IsEmpty() || Parts[2].Len()>7) return false;
                for (TCHAR D:Parts[2]) if (D<TEXT('0') || D>TEXT('9')) return false;
                Count=FCString::Atoi(*Parts[2]);
                if (Count<1 || Count>3000000) return false;
                bVertex=true;
            }
            else
            {
                if (!bVertex) return false; // vertex payload must come first
                bAfterVertex=true;
            }
            continue;
        }
        if (Parts[0] == TEXT("property"))
        {
            if (!bVertex) return false;
            if (bAfterVertex) continue; // trailing metadata not consumed
            if (Parts.Num()!=3 || (Parts[1]!=TEXT("float") && Parts[1]!=TEXT("float32"))
                || Props.Contains(Parts[2]) || Props.Num()>=256) return false;
            Props.Add(Parts[2]); Stride+=4; continue;
        }
        return false;
    }
    if (End<=0 || Stride<=0 || int64(Count)*Stride>Bytes.Num()-End) return false;
    for (const TCHAR* Name : {TEXT("x"),TEXT("y"),TEXT("z"),TEXT("opacity"),
        TEXT("f_dc_0"),TEXT("f_dc_1"),TEXT("f_dc_2"),
        TEXT("scale_0"),TEXT("scale_1"),TEXT("scale_2"),
        TEXT("rot_0"),TEXT("rot_1"),TEXT("rot_2"),TEXT("rot_3")})
        if (!Props.Contains(Name)) return false;
    int32 SH=0;
    for (const FString& Name:Props) if (Name.StartsWith(TEXT("f_rest_"),ESearchCase::CaseSensitive)) ++SH;
    if (SH!=0 && SH!=9 && SH!=24 && SH!=45) return false;
    for (int32 I=0;I<SH;++I)
        if (!Props.Contains(FString::Printf(TEXT("f_rest_%d"),I))) return false;
    // Reject invalid floating-point inputs before the upstream quaternion math.
    const int64 VertexBytes=int64(Count)*Stride;
    for (int64 I=0;I<VertexBytes;I+=4)
    {
        float V;
        FMemory::Memcpy(&V,Bytes.GetData()+End+I,4);
        if (!FMath::IsFinite(V) || FMath::Abs(V)>1.e5f) return false;
    }
    return true;
}
"""

def transform(sources, *, with_mapping=False):
    h,c,lh,l=(sources[p] for p in (HEADER,ASSET,LOADER_H,LOADER))
    h=replace_once(h,b"#pragma once",b"#pragma once\n#define SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION 1")
    h=replace_once(h,b"struct FGaussianSplatCompressedData\n{",b"struct FGaussianSplatCompressedData\n{\n\t// Lab-only immutable worker output; never serialized.\n\tbool bLabImmutablePreparedPayload=false;")
    h=replace_once(h,b"\tbool LoadFromPly(const FString& FilePath);",
        b"\tbool LoadFromPly(const FString& FilePath);\n"
        b"\t// Worker-safe plain CPU payload; no UObject access or GPU submission.\n"
        b"\tstatic TSharedPtr<FGaussianSplatCompressedData> PrepareLabPly(const FString& FilePath);")
    start=b"bool UGaussianSplatAsset::BuildCompressedDataFromRuntimeData()\n{"
    end=b"\nvoid UGaussianSplatAsset::CacheSerializedCompressedDataFromRuntimeData()"
    if c.count(start)!=1 or c.count(end)!=1:
        raise ValueError("Unexpected compression function boundaries")
    i=c.index(start); j=c.index(end,i)
    # Share upstream quantization exactly, not a second implementation.
    body=c[i:j]
    body=replace_once(body,start,
        b"static bool LabCompress(const TSharedPtr<FGaussianSplatData>& SplatData,\n"
        b"    TSharedPtr<FGaussianSplatCompressedData>& CompressedSplatData, const UObject* Owner)\n{")
    body=replace_once(body,b"        LogCompressedAttributeStats(this, *NewCompressed, LogScales, SHDataForStats, SortedIndices);",
        b"        if (Owner) LogCompressedAttributeStats(Owner, *NewCompressed, LogScales, SHDataForStats, SortedIndices);")
    body=replace_once(body,b"        *GetPathName(),",b'        Owner ? *Owner->GetPathName() : TEXT("<async PLY>"),')
    # Keep synchronous method on its original call path.
    body+=b"""
bool UGaussianSplatAsset::BuildCompressedDataFromRuntimeData()
{
    return LabCompress(SplatData, CompressedSplatData, this);
}

TSharedPtr<FGaussianSplatCompressedData> UGaussianSplatAsset::PrepareLabPly(const FString& FilePath)
{
    auto Data=MakeShared<FGaussianSplatData>();
    if (!FGaussianSplatPlyLoader::Load(FilePath,*Data,true)) return nullptr;
    // Reject nonfinite or extreme decoded values before quantization.
    for (const TArray<float>* A : {&Data->Positions,&Data->Colors,&Data->Normals,
            &Data->LogScales,&Data->RotationQuats,&Data->SphericalHarmonics})
        for (float V:*A) if (!FMath::IsFinite(V) || FMath::Abs(V)>1.e7f) return nullptr;
    TSharedPtr<FGaussianSplatCompressedData> Packed;
    if (!LabCompress(Data,Packed,nullptr) || !Packed || !Packed->IsValid()) return nullptr;
    return Packed;
}
"""
    c=c[:i]+body+c[j:]
    if with_mapping:
        h,c=add_mapping(h,c)
    c=replace_once(c,b"    return Packed;\n}",b"    Packed->bLabImmutablePreparedPayload=true;\n    return Packed;\n}")
    lh=replace_once(lh,b"static bool Load(const FString& FilePath, FGaussianSplatData& OutData);",
        b"static bool Load(const FString& FilePath, FGaussianSplatData& OutData, bool bLabBounded=false);")
    l=replace_once(l,b'#include "HAL/FileManager.h"',b'#include "HAL/FileManager.h"\n#include "Serialization/Archive.h"')
    sig=b"bool FGaussianSplatPlyLoader::Load(const FString& FilePath, FGaussianSplatData& OutData)"
    l=replace_once(l,sig,PREFLIGHT+b"\n"+sig[:-1]+b", bool bLabBounded)")
    l=replace_once(l,b"        if (!FFileHelper::LoadFileToArray(FileData, *FilePath))",
        b"""        if (bLabBounded)
        {
            TUniquePtr<FArchive> Reader(IFileManager::Get().CreateFileReader(*FilePath));
            if (!Reader) return false;
            const int64 Size=Reader->TotalSize();
            if (Size<=0 || Size>512ll*1024*1024) return false;
            FileData.SetNumUninitialized(Size);
            Reader->Serialize(FileData.GetData(),Size);
            if (Reader->IsError() || Reader->Tell()!=Size) return false;
        }
        else if (!FFileHelper::LoadFileToArray(FileData, *FilePath))""")
    l=replace_once(l,b"    // Parse the PLY header",
        b"""    int64 LabEnd=0;
    int32 LabCount=0, LabStride=0;
    if (bLabBounded && !LabValidateVertexLayout(FileData,LabEnd,LabCount,LabStride)) return false;

    // Parse the PLY header""")
    l=replace_once(l,b"    // Validate required properties",
        b"""    if (bLabBounded)
    {
        if (DataOffset!=LabEnd || Header.NumVertices!=LabCount || Header.IsBigEndian) return false;
        // The legacy parser resets its stride when trailing elements exist.
        Header.BytesPerVertex=LabStride;
    }
    // Validate required properties""")
    # Optional exact-content gate for the persistent render-only cache.
    # Hash the very bytes the bounded PLY parser consumes (not a second open).
    h=replace_once(h,b"#define SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION 1",
        b"#define SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION 1\n#define SPLATVIEWER_GUWINSTON_SOURCE_DIGEST 1")
    if with_mapping:
        h=replace_once(h,b"PrepareLabPly(const FString& FilePath, TArray<int32>* PackedToSource=nullptr);",
            b"PrepareLabPly(const FString& FilePath, TArray<int32>* PackedToSource=nullptr, const FString* ExpectedSourceDigest=nullptr);")
        c=replace_once(c,b"PrepareLabPly(const FString& FilePath, TArray<int32>* PackedToSource)",
            b"PrepareLabPly(const FString& FilePath, TArray<int32>* PackedToSource, const FString* ExpectedSourceDigest)")
    else:
        h=replace_once(h,b"PrepareLabPly(const FString& FilePath);",
            b"PrepareLabPly(const FString& FilePath, const FString* ExpectedSourceDigest=nullptr);")
        c=replace_once(c,b"PrepareLabPly(const FString& FilePath)",
            b"PrepareLabPly(const FString& FilePath, const FString* ExpectedSourceDigest)")
    c=replace_once(c,b"FGaussianSplatPlyLoader::Load(FilePath,*Data,true)",
        b"FGaussianSplatPlyLoader::Load(FilePath,*Data,true,ExpectedSourceDigest)")
    lh=replace_once(lh,b"bool bLabBounded=false);",
        b"bool bLabBounded=false, const FString* ExpectedSourceDigest=nullptr);")
    l=replace_once(l,b"bool bLabBounded)",b"bool bLabBounded, const FString* ExpectedSourceDigest)")
    l=replace_once(l,b'#include "Serialization/Archive.h"',
        b'#include "Serialization/Archive.h"\n#include "Hash/Blake3.h"')
    l=replace_once(l,b"    int64 LabEnd=0;",
        b"""    if (ExpectedSourceDigest)
    {
        if (!bLabBounded || FileData.Num()<=0 || FileData.Num()>512ll*1024*1024) return false;
        const FString Digest=LexToString(FBlake3::HashBuffer(FileData.GetData(),uint64(FileData.Num())));
        if (!Digest.Equals(*ExpectedSourceDigest,ESearchCase::IgnoreCase)) return false;
    }
    int64 LabEnd=0;""")
    return dict(zip((HEADER,ASSET,LOADER_H,LOADER),(h,c,lh,l)))


def add_mapping(h,c):
    """Compose the optional mapping in the SAME compression implementation."""
    h=replace_once(h,b"#define SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION 1",
        b"#define SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION 1\n#define SPLATVIEWER_GUWINSTON_BINDING_MAPPING 1")
    h=replace_once(h,b"\tstatic TSharedPtr<FGaussianSplatCompressedData> PrepareLabPly(const FString& FilePath);",
        b"\tstatic TSharedPtr<FGaussianSplatCompressedData> PrepareLabPly(const FString& FilePath, TArray<int32>* PackedToSource=nullptr);\n"
        b"\tvoid EnableLabSourceMapping(bool bEnable) { bLabKeepSourceMapping=bEnable; LabPackedToSource.Reset(); }\n"
        b"\tTArray<int32> TakeLabPackedToSource() { return MoveTemp(LabPackedToSource); }")
    h=replace_once(h,b"\tbool BuildCompressedDataFromRuntimeData();",
        b"\tbool bLabKeepSourceMapping=false;\n\tTArray<int32> LabPackedToSource;\n\tbool BuildCompressedDataFromRuntimeData();")
    c=replace_once(c,b"bool UGaussianSplatAsset::LoadFromPly(const FString& FilePath)\n{",
        b"bool UGaussianSplatAsset::LoadFromPly(const FString& FilePath)\n{\n    LabPackedToSource.Reset();")
    c=replace_once(c,b"TSharedPtr<FGaussianSplatCompressedData>& CompressedSplatData, const UObject* Owner)\n{",
        b"TSharedPtr<FGaussianSplatCompressedData>& CompressedSplatData, const UObject* Owner, TArray<int32>* PackedToSource)\n{\n    if (PackedToSource) PackedToSource->Reset();")
    c=replace_once(c,b"    CompressedSplatData = MoveTemp(NewCompressed);\n    return true;\n}",
        b"    if (PackedToSource) *PackedToSource=MoveTemp(SortedIndices);\n    CompressedSplatData = MoveTemp(NewCompressed);\n    return true;\n}")
    c=replace_once(c,b"    return LabCompress(SplatData, CompressedSplatData, this);",
        b"    LabPackedToSource.Reset();\n    return LabCompress(SplatData, CompressedSplatData, this,bLabKeepSourceMapping?&LabPackedToSource:nullptr);")
    c=replace_once(c,b"UGaussianSplatAsset::PrepareLabPly(const FString& FilePath)\n{",
        b"UGaussianSplatAsset::PrepareLabPly(const FString& FilePath, TArray<int32>* PackedToSource)\n{\n    if (PackedToSource) PackedToSource->Reset();")
    c=replace_once(c,b"    if (!LabCompress(Data,Packed,nullptr) || !Packed || !Packed->IsValid()) return nullptr;",
        b"    if (!LabCompress(Data,Packed,nullptr,PackedToSource) || !Packed || !Packed->IsValid()) {\n"
        b"        if (PackedToSource) PackedToSource->Reset();\n        return nullptr;\n    }")
    return h,c


def apply(plugin, *, with_mapping=False):
    root=Path(plugin)
    sources={}
    for rel,expected in PIN.items():
        raw=(root/rel).read_bytes()
        if blob(raw)!=expected:
            raise ValueError("Unexpected upstream blob; refusing patch: "+str(rel))
        sources[rel]=raw.replace(b"\r\n",b"\n")
    patched=transform(sources, with_mapping=with_mapping)
    for rel,data in patched.items():
        (root/rel).write_bytes(data)
    return {str(p):blob(data) for p,data in patched.items()}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plugin")
    p.add_argument("--with-binding-mapping",action="store_true")
    args=p.parse_args()
    for path,sha in apply(args.plugin,with_mapping=args.with_binding_mapping).items(): print(path,sha)
