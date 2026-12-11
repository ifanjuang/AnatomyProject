"""Tests for pinned static GPU cache patch composition, not native execution."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import patch_guwinston_gpu_cache as p
import patch_guwinston_async as async_patch
import patch_guwinston_radix as radix


def fixture():
    return {
        p.H:b"#pragma once\n    void UnregisterProxy(const FGaussianSplatSceneProxy* Proxy);\n    /** Returns true if ValidProxies matches the current CachedProxySet and buffers are live. */\n",
        p.C:b"""#include "GaussianSplatCVars.h"
void FGaussianSplatViewExtension::RebuildStaticBuffers(
    FRHICommandListImmediate& RHICmdList,
    const TArray<const FGaussianSplatSceneProxy*>& ValidProxies)
{
    int32 TotalSplats = 0;
    int32 TotalChunks = 0;
    auto UploadStaticBufferToPooled = [&](
        TRefCountPtr<FRDGPooledBuffer>& InOutPooled)
    {
        // fixture
    };

    UploadStaticBufferToPooled(StaticPackedPositionPooled,fixture);
    UploadStaticBufferToPooled(StaticPackedColorPooled,fixture);
    UploadStaticBufferToPooled(StaticPackedRotationPooled,fixture);
    UploadStaticBufferToPooled(StaticPackedScalePooled,fixture);
    UploadStaticBufferToPooled(StaticChunkPositionMinPooled,fixture);
    UploadStaticBufferToPooled(StaticChunkPositionMaxPooled,fixture);
    UploadStaticBufferToPooled(StaticObjectIndexPooled,fixture);
    UploadStaticBufferToPooled(StaticPackedSHDataPooled,fixture);
    UploadStaticBufferToPooled(StaticSHCodebookPooled,fixture);
    CachedProxySet = ValidProxies;
    bCachedEnableHigherOrderSH = bEnableHigherOrderSH;
}
void FGaussianSplatViewExtension::PrePostProcessPass_RenderThread()
{
    TRACE_CPUPROFILER_EVENT_SCOPE(GaussianSplat_PrePostProcessPass_CPU);
}
""",
    }


class GpuCachePatchTests(unittest.TestCase):
    def test_complete_static_snapshot(self):
        out=p.transform(fixture())
        h,c=out[p.H],out[p.C]
        for name in p.STREAMS:
            n=name.encode()
            self.assertIn(b"TRefCountPtr<FRDGPooledBuffer> "+n+b";",h)
            self.assertIn(b"Static"+n+b"Pooled=E."+n+b";",c)
            self.assertIn(b"E."+n+b"=Static"+n+b"Pooled;",c)
        for name in p.COUNTS:
            n=name.encode()
            self.assertIn(b"Cached"+n+b"=E."+n+b";",c)
            self.assertIn(b"E."+n+b"=Cached"+n+b";",c)
        for name in p.OFFSETS:
            self.assertIn(b"Cached"+name.encode()+b".Init(0u,1);",c)
        self.assertIn(b"TWeakPtr<FGaussianSplatCompressedData> Payload;",h)
        self.assertIn(b"Entry.Payload.Pin()!=Data || Entry.bSH!=bSH",c)
        self.assertIn(b"Proxies.Num()!=1",c)
        self.assertIn(b"Data->bLabImmutablePreparedPayload",c)
        self.assertIn(b"Bytes>Limit || LabStaticLRU.Num()>8",c)
        self.assertIn(b'gs.LabStaticCacheMiB"), 0',c)
        self.assertLess(c.index(b"if (TryLabStaticCache(ValidProxies"),c.index(b"int32 TotalSplats = 0;"))
        self.assertIn(b"RememberLabStaticCache(ValidProxies,bEnableHigherOrderSH);",c)
        self.assertIn(b"PruneLabStaticCache(LabStaticCacheLimit());",c)
        self.assertFalse(set(map(str,p.PIN)) & set(map(str,async_patch.PIN)))
        self.assertFalse(set(map(str,p.PIN)) & set(map(str,radix.PIN)))

    def test_prewarm_uses_shared_uploader_without_active_state(self):
        out=p.transform(fixture())
        c=out[p.C]
        warm=c.split(b"void FGaussianSplatViewExtension::WarmLabStaticCache(",1)[1].split(b"bool QueueGaussianSplatLabGpuWarm(",1)[0]
        self.assertEqual(warm.count(b"LabUploadStaticBufferToPooled(RHICmdList,E."),9)
        self.assertEqual(c.count(b"static void LabUploadStaticBufferToPooled("),1)
        self.assertNotIn(b"auto UploadStaticBufferToPooled",c)
        self.assertNotIn(b"CachedProxySet=",warm)
        self.assertNotIn(b"StaticPackedPositionPooled=",warm)
        self.assertIn(b"PruneLabStaticCache(Limit-E.Bytes);",warm)
        self.assertIn(b"ObjectIndices.SetNumZeroed",warm)
        self.assertIn(b"ENQUEUE_RENDER_COMMAND(GaussianSplatLabWarm)",c)
        self.assertIn(b"QueueGaussianSplatLabGpuWarm",out[p.API])

    def test_gpu_fence_acknowledgement_is_not_command_submission(self):
        out=p.transform(fixture())
        h,c,api=out[p.H],out[p.C],out[p.API]
        self.assertIn(b"FGPUFenceRHIRef UploadFence;",h)
        self.assertIn(b"UploadFence->Poll()",h)
        self.assertIn(b"Ticket->State.Store(ELabGpuWarmState::UploadComplete)",h)
        self.assertIn(b"Ticket->State.Store(ELabGpuWarmState::Rejected)",h)
        self.assertIn(b"TAtomic<ELabGpuWarmState>",api)
        self.assertIn(b"RHICreateGPUFence",c)
        self.assertEqual(c.count(b"RHICmdList.WriteGPUFence(E.UploadFence)"),2)
        self.assertIn(b"E.PumpTicket();",c)
        self.assertIn(b"E.RejectTicket(); LabStaticLRU.RemoveAt(I);",c)
        self.assertIn(b"[Payload,Extension,Ticket]",c)
        self.assertNotIn(b"UploadFence->Wait",h+c)
        self.assertNotIn(b"FlushRenderingCommands",h+c)

    def test_fail_closed_and_require_async(self):
        sources=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for rel,data in sources.items():
                target=root/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)
            marker=root/p.BASE/"Public/GaussianSplatAsset.h"
            marker.write_bytes(b"#pragma once\n")
            pins={rel:p.blob(data) for rel,data in sources.items()}
            with patch.object(p,"PIN",pins):
                with self.assertRaises(ValueError):
                    p.apply(root)
                marker.write_bytes(b"#define SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION 1\nbool bLabImmutablePreparedPayload=false;\n")
                (root/p.C).write_bytes(sources[p.C]+b"// unexpected")
                with self.assertRaises(ValueError):
                    p.apply(root)
                self.assertEqual((root/p.H).read_bytes(),sources[p.H])
                (root/p.C).write_bytes(sources[p.C])
                self.assertEqual(len(p.apply(root)),3)
                with self.assertRaises(ValueError):
                    p.apply(root)


if __name__=="__main__":
    unittest.main()
