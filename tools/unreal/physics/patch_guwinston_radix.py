"""Install a narrow exported bridge in a disposable Guwinston lab copy.
No original sort algorithm or renderer code is modified or copied.
"""
import argparse
import json
from pathlib import Path
from patch_guwinston_mapping import blob

PIN={
    'Source/GaussianSplatting/Private/DeviceRadixSort.h':'5fc8adac616c81b6b7e7b07130a76e9df4f4a7bb',
    'Source/GaussianSplatting/Private/DeviceRadixSort.cpp':'022f17120e51c0aeafe02a944b6d368caa62c35b',
    'Shaders/Sort/DeviceRadixSort.usf':'a13df3387342b7249030f2f9c6237596aa127063',
    'Shaders/Sort/DeviceRadixSortCommon.ush':'a5fc1d5ab15e1d1d0792b01a2a8d943834ac648a',
    'Shaders/Sort/DeviceRadixSortMobileSafe.ush':'dcbbd020ae225f7991aebe0d7a21f9c6e191953f',
    'Source/GaussianSplatting/GaussianSplatting.Build.cs':'df64f1881332def4fb9cf72608bf504a91325785',
    'GaussianSplattingRenderer.uplugin':'b402f12641e14b30ab60fe2bbfb577e57008a8da',
}
HEADER = r'''#pragma once
#include "CoreMinimal.h"
#include "RenderGraphResources.h"

class FRDGBuilder;
namespace SplatLabRadixBridge
{
    GAUSSIANSPLATTING_API bool IsSupported_RenderThread();
    // In-place ascending full uint32 sort, no count readback or truncated keys.
    // Requires exact N typed R32_UINT key and value buffers in this graph.
    GAUSSIANSPLATTING_API bool Enqueue_RenderThread(FRDGBuilder& Graph,
        FRDGBufferRef Keys, FRDGBufferRef Values, uint32 Count);
}
'''
SOURCE = r'''#include "SplatLabRadixBridge.h"
#include "DeviceRadixSort.h"
#include "RenderGraphBuilder.h"
#include "RenderingThread.h"

bool SplatLabRadixBridge::IsSupported_RenderThread()
{
    check(IsInRenderingThread());
    return GMaxRHIFeatureLevel>=ERHIFeatureLevel::SM6 && DeviceRadixSort::IsSupported();
}

bool SplatLabRadixBridge::Enqueue_RenderThread(FRDGBuilder& Graph,
    FRDGBufferRef Keys, FRDGBufferRef Values, uint32 Count)
{
    check(IsInRenderingThread());
    if (!IsSupported_RenderThread() || !Keys || !Values || Keys==Values ||
        Count==0 || Count>50000000u)
        return false;
    const auto Valid=[Count](FRDGBufferRef B)
    {
        return B->Desc.BytesPerElement==sizeof(uint32) &&
            B->Desc.NumElements==Count &&
            !EnumHasAnyFlags(B->Desc.Usage,EBufferUsageFlags::StructuredBuffer) &&
            EnumHasAllFlags(B->Desc.Usage,EBufferUsageFlags::ShaderResource | EBufferUsageFlags::UnorderedAccess);
    };
    if (!Valid(Keys) || !Valid(Values)) return false;
    FRDGBufferDesc Desc=FRDGBufferDesc::CreateBufferDesc(sizeof(uint32),Count);
    Desc.Usage |= EBufferUsageFlags::ShaderResource | EBufferUsageFlags::UnorderedAccess;
    FRDGBufferRef K[2]={Keys,Graph.CreateBuffer(Desc,TEXT("SplatLab.RadixKeyScratch"))};
    FRDGBufferRef V[2]={Values,Graph.CreateBuffer(Desc,TEXT("SplatLab.RadixValueScratch"))};
    DeviceRadixSort::FOptions Options;
    Options.PassCount=4u;
    Options.FirstBit=0u;
    Options.bWriteFinalKeys=true;
    Options.bFirstPayloadIsIdentity=false;
    // Four passes return both streams to slot zero. No FinalValues override.
    bool bInInput=false;
    DeviceRadixSort::Enqueue(Graph,K,V,Count,nullptr,&bInInput,&Options,nullptr);
    check(bInInput);
    return bInInput;
}
'''


def apply(plugin, lab):
    plugin,lab=Path(plugin),Path(lab)
    for rel,expected in PIN.items():
        if blob((plugin/rel).read_bytes())!=expected:
            raise ValueError('Unexpected pinned radix source: '+rel)
    header=plugin/'Source/GaussianSplatting/Public/SplatLabRadixBridge.h'
    source=plugin/'Source/GaussianSplatting/Private/SplatLabRadixBridge.cpp'
    build=lab/'Source/SplatDeformationLab/SplatDeformationLab.Build.cs'
    descriptor=lab/'SplatDeformationLab.uplugin'
    if header.exists() or source.exists(): raise ValueError('Bridge already exists')
    cs=build.read_text(encoding='utf-8')
    anchor='PrivateDependencyModuleNames.AddRange(new[] { "Projects" });'
    if cs.count(anchor)!=1 or 'SPLATLAB_WITH_GUWINSTON_RADIX' in cs:
        raise ValueError('Unexpected lab build rules')
    d=json.loads(descriptor.read_text(encoding='utf-8'))
    deps=d.setdefault('Plugins',[])
    if any(x['Name']=='GaussianSplattingRenderer' for x in deps):
        raise ValueError('Radix dependency already installed')
    deps.append(dict(Name='GaussianSplattingRenderer',Enabled=True))
    # Validate all inputs before changing this disposable copy.
    header.write_text(HEADER,encoding='utf-8')
    source.write_text(SOURCE,encoding='utf-8')
    build.write_text(cs.replace(anchor,anchor+'\n        PrivateDependencyModuleNames.Add("GaussianSplatting");\n        PrivateDefinitions.Add("SPLATLAB_WITH_GUWINSTON_RADIX=1");'),encoding='utf-8')
    descriptor.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plugin');p.add_argument('lab')
    a=p.parse_args();apply(a.plugin,a.lab)
