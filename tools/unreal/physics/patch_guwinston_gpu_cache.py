"""Opt-in reuse of immutable single-object static GPU buffers.

Pinned Guwinston source patch; requires async preparation. No shader or sort
modifications. Retained pooled references are not proof of physical VRAM
residency or GPU completion. Original multi-object merge remains untouched.
"""
import argparse
from pathlib import Path
from patch_guwinston_mapping import blob, replace_once

BASE=Path("Source/GaussianSplatting")
H=BASE/"Public/GaussianSplatViewExtension.h"
C=BASE/"Private/GaussianSplatViewExtension.cpp"
API=BASE/"Public/GaussianSplatLabGpuCache.h"
PIN={H:"3d96825bbd28674f5260673cb4c3ce178cbe7d1d",
     C:"635d9f0d7816d86a9134c7125aa3667f04da0e22"}
STREAMS=("PackedPosition","PackedColor","PackedRotation","PackedScale",
         "PackedSHData","SHCodebook","ChunkPositionMin","ChunkPositionMax","ObjectIndex")
COUNTS=("TotalSplats","TotalChunks","TotalSHCodebookEntries","TotalSHWords")
OFFSETS=("SplatOffsets","ChunkOffsets","SHCodebookOffsets","SHWordOffsets")

API_SOURCE=b"""#pragma once
#include "CoreMinimal.h"
struct FGaussianSplatCompressedData;
enum class ELabGpuWarmState : uint8 { Pending, UploadComplete, Rejected };
// Single-request acknowledgement, never a presentation or physical residency proof.
struct FGaussianSplatLabWarmTicket {
    TAtomic<ELabGpuWarmState> State{ELabGpuWarmState::Pending};
};
using FLabGpuWarmTicket = TSharedPtr<FGaussianSplatLabWarmTicket, ESPMode::ThreadSafe>;
// Returns true only if a render command was queued.
GAUSSIANSPLATTING_API bool QueueGaussianSplatLabGpuWarm(
    const TSharedPtr<FGaussianSplatCompressedData>& Payload,
    const FLabGpuWarmTicket& Ticket);
"""

def share_uploader(c):
    start=b"    auto UploadStaticBufferToPooled = [&](\n"
    end=b"    };\n\n    UploadStaticBufferToPooled(StaticPackedPositionPooled,"
    if c.count(start)!=1 or c.count(end)!=1:
        raise ValueError("Unexpected upstream static uploader boundaries")
    i=c.index(start)
    j=c.index(end,i)+len(b"    };")
    old=c[i:j]
    helper=replace_once(old,start,b"static void LabUploadStaticBufferToPooled(\n        FRHICommandListImmediate& RHICmdList,\n")
    helper=helper[:-len(b"    };")]+b"}"
    c=c[:i]+c[j:]
    if c.count(b"    UploadStaticBufferToPooled(")!=9:
        raise ValueError("Unexpected static buffer stream count")
    c=c.replace(b"    UploadStaticBufferToPooled(",b"    LabUploadStaticBufferToPooled(RHICmdList,")
    return replace_once(c,b"void FGaussianSplatViewExtension::PruneLabStaticCache(",helper+b"\n\nvoid FGaussianSplatViewExtension::PruneLabStaticCache(")


def transform(sources):
    h,c=sources[H],sources[C]
    h=replace_once(h,b"#pragma once",b'#pragma once\n#include "GaussianSplatLabGpuCache.h"')
    h=replace_once(h,b"    void UnregisterProxy(const FGaussianSplatSceneProxy* Proxy);",b"    void UnregisterProxy(const FGaussianSplatSceneProxy* Proxy);\n    void WarmLabStaticCache(FRHICommandListImmediate& RHICmdList,const TSharedPtr<FGaussianSplatCompressedData>& Data,const FLabGpuWarmTicket& Ticket);")
    members="".join("        TRefCountPtr<FRDGPooledBuffer> "+n+";\n" for n in STREAMS)
    members+="".join("        int32 "+n+"=0;\n" for n in COUNTS)
    block="""
    // Lab cache is accessed on the render thread only. Weak CPU identity
    // neither resurrects evicted RAM payloads nor retains source actors.
    struct FLabStaticSnapshot
    {
        TWeakPtr<FGaussianSplatCompressedData> Payload;
        bool bSH=false;
        uint64 Bytes=0;
        FGPUFenceRHIRef UploadFence;
        FLabGpuWarmTicket Ticket;
        void RejectTicket() {
            if (Ticket) Ticket->State.Store(ELabGpuWarmState::Rejected);
            Ticket.Reset();
        }
        void PumpTicket() {
            if (Ticket && UploadFence.IsValid() && UploadFence->Poll()) {
                Ticket->State.Store(ELabGpuWarmState::UploadComplete);
                UploadFence.SafeRelease();
            }
        }
"""+members+"""    };
    TArray<FLabStaticSnapshot> LabStaticLRU;
    void PruneLabStaticCache(uint64 Limit);
    bool TryLabStaticCache(const TArray<const FGaussianSplatSceneProxy*>& Proxies, bool bSH);
    void RememberLabStaticCache(const TArray<const FGaussianSplatSceneProxy*>& Proxies, bool bSH);

"""
    h=replace_once(h,b"    /** Returns true if ValidProxies matches the current CachedProxySet and buffers are live. */",
                   block.encode()+b"    /** Returns true if ValidProxies matches the current CachedProxySet and buffers are live. */")
    c=replace_once(c,b'#include "GaussianSplatCVars.h"',b'''#include "GaussianSplatCVars.h"
#include "HAL/IConsoleManager.h"
#include "GaussianSplatLabGpuCache.h"
#include "RenderingThread.h"

static TAutoConsoleVariable<int32> CVarLabStaticCacheMiB(
    TEXT("gs.LabStaticCacheMiB"), 0,
    TEXT("Experimental retained static buffer budget in MiB (0 disables). Not a total VRAM cap."),
    ECVF_RenderThreadSafe);
static uint64 LabStaticCacheLimit()
{
    return uint64(FMath::Clamp(CVarLabStaticCacheMiB.GetValueOnRenderThread(),0,4096))*1024u*1024u;
}
''')
    helpers="""
void FGaussianSplatViewExtension::PruneLabStaticCache(uint64 Limit)
{
    check(IsInRenderingThread());
    for (int32 I=LabStaticLRU.Num()-1;I>=0;--I) {
        auto& E=LabStaticLRU[I];
        if (!E.Payload.IsValid()) { E.RejectTicket(); LabStaticLRU.RemoveAt(I); }
    }
    uint64 Bytes=0;
    for (const auto& E:LabStaticLRU) Bytes+=E.Bytes;
    while (!LabStaticLRU.IsEmpty() && (Bytes>Limit || LabStaticLRU.Num()>8))
    {
        Bytes-=LabStaticLRU[0].Bytes;
        LabStaticLRU[0].RejectTicket();
        LabStaticLRU.RemoveAt(0);
    }
    for (auto& E:LabStaticLRU) E.PumpTicket();
}

bool FGaussianSplatViewExtension::TryLabStaticCache(
    const TArray<const FGaussianSplatSceneProxy*>& Proxies,bool bSH)
{
    const uint64 Limit=LabStaticCacheLimit();
    PruneLabStaticCache(Limit);
    if (!Limit || Proxies.Num()!=1) return false;
    const auto& Data=Proxies[0]->CompressedCPUData;
    if (!Data || !Data->bLabImmutablePreparedPayload) return false;
    for (int32 I=0;I<LabStaticLRU.Num();++I)
    {
        auto& Entry=LabStaticLRU[I];
        if (Entry.Payload.Pin()!=Data || Entry.bSH!=bSH) continue;
        FLabStaticSnapshot E=MoveTemp(Entry);
        LabStaticLRU.RemoveAt(I);
"""+ "".join("        Static"+n+"Pooled=E."+n+";\n" for n in STREAMS)+ "".join("        Cached"+n+"=E."+n+";\n" for n in COUNTS)+ "".join("        Cached"+n+".Init(0u,1);\n" for n in OFFSETS)+"""        CachedProxySet=Proxies;
        bCachedEnableHigherOrderSH=bSH;
        LabStaticLRU.Add(MoveTemp(E));
        return true;
    }
    return false;
}

void FGaussianSplatViewExtension::RememberLabStaticCache(
    const TArray<const FGaussianSplatSceneProxy*>& Proxies,bool bSH)
{
    const uint64 Limit=LabStaticCacheLimit();
    if (!Limit || Proxies.Num()!=1) return;
    const auto& Data=Proxies[0]->CompressedCPUData;
    if (!Data || !Data->bLabImmutablePreparedPayload) return;
    // Logical buffer sizes from the pinned upload path, not physical allocation.
    const uint64 Bytes=22ull*CachedTotalSplats+32ull*CachedTotalChunks+
        4ull*CachedTotalSHWords+4ull*CachedTotalSHCodebookEntries;
    if (!Bytes || Bytes>Limit || !IsStaticCacheValid(Proxies)) return;
    for (int32 I=LabStaticLRU.Num()-1;I>=0;--I)
        if (LabStaticLRU[I].Payload.Pin()==Data && LabStaticLRU[I].bSH==bSH) {
            LabStaticLRU[I].RejectTicket(); LabStaticLRU.RemoveAt(I);
        }
    FLabStaticSnapshot E;
    E.Payload=Data;
    E.bSH=bSH;
    E.Bytes=Bytes;
"""+ "".join("    E."+n+"=Static"+n+"Pooled;\n" for n in STREAMS)+ "".join("    E."+n+"=Cached"+n+";\n" for n in COUNTS)+"""    LabStaticLRU.Add(MoveTemp(E));
    PruneLabStaticCache(Limit);
}

"""
    c=replace_once(c,b"void FGaussianSplatViewExtension::RebuildStaticBuffers(",helpers.encode()+b"void FGaussianSplatViewExtension::RebuildStaticBuffers(")
    c=replace_once(c,b"    int32 TotalSplats = 0;\n    int32 TotalChunks = 0;",
        b"    if (TryLabStaticCache(ValidProxies,bEnableHigherOrderSH)) return;\n    int32 TotalSplats = 0;\n    int32 TotalChunks = 0;")
    c=replace_once(c,b"    CachedProxySet = ValidProxies;\n    bCachedEnableHigherOrderSH = bEnableHigherOrderSH;",
        b"    CachedProxySet = ValidProxies;\n    bCachedEnableHigherOrderSH = bEnableHigherOrderSH;\n    RememberLabStaticCache(ValidProxies,bEnableHigherOrderSH);")
    c=replace_once(c,b"    TRACE_CPUPROFILER_EVENT_SCOPE(GaussianSplat_PrePostProcessPass_CPU);",
        b"    TRACE_CPUPROFILER_EVENT_SCOPE(GaussianSplat_PrePostProcessPass_CPU);\n    PruneLabStaticCache(LabStaticCacheLimit());")
    c=share_uploader(c)
    warm=r"""
// One immutable payload, no proxy/actor creation and no mutation of the
// currently selected global buffers, offsets, sorter or view history.
void FGaussianSplatViewExtension::WarmLabStaticCache(
    FRHICommandListImmediate& RHICmdList,const TSharedPtr<FGaussianSplatCompressedData>& Data,const FLabGpuWarmTicket& Ticket)
{
    check(IsInRenderingThread());
    const uint64 Limit=LabStaticCacheLimit();
    PruneLabStaticCache(Limit);
    if (!Ticket) return;
    auto Reject=[&](){Ticket->State.Store(ELabGpuWarmState::Rejected);};
    if (!Limit || !Data || !Data->bLabImmutablePreparedPayload || !Data->IsValid() ||
        Data->SplatCount>3000000 || GMaxRHIFeatureLevel<ERHIFeatureLevel::SM5) { Reject(); return; }
    // A real RHI fence is written after the static upload commands. Never wait
    // on the render thread; poll only when rendering makes progress.
    auto Fence=RHICreateGPUFence(FName(TEXT("SplatLabStaticUpload")));
    if (!Fence.IsValid()) { Reject(); return; }
    const bool bSH=GaussianSplatCVars::GetEnableHigherOrderSHOnRenderThread()!=0;
    for (int32 I=0;I<LabStaticLRU.Num();++I)
    {
        if (LabStaticLRU[I].Payload.Pin()==Data && LabStaticLRU[I].bSH==bSH)
        {
            FLabStaticSnapshot E=MoveTemp(LabStaticLRU[I]);
            LabStaticLRU.RemoveAt(I);
            E.RejectTicket();
            E.UploadFence=Fence;
            E.Ticket=Ticket;
            RHICmdList.WriteGPUFence(E.UploadFence);
            LabStaticLRU.Add(MoveTemp(E));
            return;
        }
    }
    FLabStaticSnapshot E;
    E.Payload=Data;
    E.bSH=bSH;
    E.TotalSplats=Data->SplatCount;
    E.TotalChunks=Data->GetChunkCount();
    E.TotalSHWords=bSH?Data->PackedSHData.Num():0;
    E.TotalSHCodebookEntries=bSH?Data->SHCodebook.Num():0; // match the upstream merged counts
    E.Bytes=22ull*E.TotalSplats+32ull*E.TotalChunks+4ull*E.TotalSHWords+4ull*E.TotalSHCodebookEntries;
    if (!E.Bytes || E.Bytes>Limit) { Reject(); return; }
    PruneLabStaticCache(Limit-E.Bytes);
    // Eight retained entries maximum including this candidate.
    while (LabStaticLRU.Num()>=8) { LabStaticLRU[0].RejectTicket(); LabStaticLRU.RemoveAt(0); }
    TArray<uint32> ObjectIndices;
    ObjectIndices.SetNumZeroed(E.TotalSplats);
    LabUploadStaticBufferToPooled(RHICmdList,E.PackedPosition,
        sizeof(uint16),Data->PackedPositions.Num(),Data->PackedPositions.GetData(),
        Data->PackedPositions.Num()*sizeof(uint16),TEXT("GS_WarmPackedPositions"),false);
    LabUploadStaticBufferToPooled(RHICmdList,E.PackedColor,
        sizeof(uint32),E.TotalSplats,Data->PackedColors.GetData(),
        E.TotalSplats*sizeof(uint32),TEXT("GS_WarmPackedColors"),true);
    LabUploadStaticBufferToPooled(RHICmdList,E.PackedRotation,
        sizeof(uint32),E.TotalSplats,Data->PackedRotations.GetData(),
        E.TotalSplats*sizeof(uint32),TEXT("GS_WarmPackedRotations"),true);
    LabUploadStaticBufferToPooled(RHICmdList,E.PackedScale,
        sizeof(uint32),E.TotalSplats,Data->PackedScales.GetData(),
        E.TotalSplats*sizeof(uint32),TEXT("GS_WarmPackedScales"),true);
    LabUploadStaticBufferToPooled(RHICmdList,E.ChunkPositionMin,
        sizeof(FVector4f),E.TotalChunks,Data->ChunkPositionMins.GetData(),
        E.TotalChunks*sizeof(FVector4f),TEXT("GS_WarmChunkMin"),true);
    LabUploadStaticBufferToPooled(RHICmdList,E.ChunkPositionMax,
        sizeof(FVector4f),E.TotalChunks,Data->ChunkPositionMaxs.GetData(),
        E.TotalChunks*sizeof(FVector4f),TEXT("GS_WarmChunkMax"),true);
    LabUploadStaticBufferToPooled(RHICmdList,E.ObjectIndex,
        sizeof(uint32),E.TotalSplats,ObjectIndices.GetData(),
        E.TotalSplats*sizeof(uint32),TEXT("GS_WarmObjectIndex"),false);
    if (E.TotalSHWords>0)
    {
        LabUploadStaticBufferToPooled(RHICmdList,E.PackedSHData,
            sizeof(uint32),E.TotalSHWords,Data->PackedSHData.GetData(),
            E.TotalSHWords*sizeof(uint32),TEXT("GS_WarmSHData"),true);
        LabUploadStaticBufferToPooled(RHICmdList,E.SHCodebook,
            sizeof(float),E.TotalSHCodebookEntries,Data->SHCodebook.GetData(),
            E.TotalSHCodebookEntries*sizeof(float),TEXT("GS_WarmSHCodebook"),true);
    }
    E.UploadFence=Fence;
    E.Ticket=Ticket;
    RHICmdList.WriteGPUFence(E.UploadFence);
    LabStaticLRU.Add(MoveTemp(E));
    PruneLabStaticCache(Limit);
}

bool QueueGaussianSplatLabGpuWarm(const TSharedPtr<FGaussianSplatCompressedData>& Payload,const FLabGpuWarmTicket& Ticket)
{
    check(IsInGameThread());
    if (!Ticket || !Payload || !Payload->bLabImmutablePreparedPayload ||
        CVarLabStaticCacheMiB.GetValueOnGameThread()<=0) return false;
    // Capture the singleton on the game thread; never read Instance while it
    // is being replaced/destroyed on that thread.
    auto Extension=FGaussianSplatViewExtension::Get();
    if (!Extension) return false;
    ENQUEUE_RENDER_COMMAND(GaussianSplatLabWarm)(
        [Payload,Extension,Ticket](FRHICommandListImmediate& RHICmdList)
        {
            Extension->WarmLabStaticCache(RHICmdList,Payload,Ticket);
        });
    return true;
}

"""
    c=replace_once(c,b"void FGaussianSplatViewExtension::RebuildStaticBuffers(",warm.encode()+b"void FGaussianSplatViewExtension::RebuildStaticBuffers(")
    return {H:h,C:c,API:API_SOURCE}


def apply(plugin):
    root=Path(plugin)
    marker=(root/BASE/"Public/GaussianSplatAsset.h").read_bytes()
    if b"#define SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION 1" not in marker or b"bool bLabImmutablePreparedPayload=false;" not in marker:
        raise ValueError("Requires the immutable async preparation patch first")
    sources={}
    for rel,expected in PIN.items():
        raw=(root/rel).read_bytes()
        if blob(raw)!=expected:
            raise ValueError("Unexpected upstream view extension: "+str(rel))
        sources[rel]=raw.replace(b"\r\n",b"\n")
    if (root/API).exists():
        raise ValueError("Unexpected existing GPU cache API header")
    patched=transform(sources)
    for rel,data in patched.items(): (root/rel).write_bytes(data)
    return {str(p):blob(data) for p,data in patched.items()}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plugin")
    for path,sha in apply(p.parse_args().plugin).items(): print(path,sha)
