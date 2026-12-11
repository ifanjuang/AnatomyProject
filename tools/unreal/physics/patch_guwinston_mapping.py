"""Apply only to a disposable prepared Guwinston plugin copy.
Do not patch an unrecognized upstream revision or persist mapping in .uassets.
"""
import argparse
import hashlib
from pathlib import Path

BASE=Path('Source/GaussianSplatting')
PIN={
    BASE/'Public/GaussianSplatAsset.h':'3c0891851a8f31c6ba9afcf2f11bf5e883ed7ffd',
    BASE/'Private/GaussianSplatAsset.cpp':'757aee8658f18d93b98c49ecc276a00edd80a41a',
    BASE/'Private/GaussianSplatPlyLoader.cpp':'72a3b1ff3dc71e73d47ddf2d925ab7cc32bff639',
}


def blob(data):
    data=data.replace(b'\r\n',b'\n')
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()


def replace_once(data,old,new):
    if data.count(old)!=1:
        raise ValueError('Expected exactly one pinned source anchor: '+repr(old))
    return data.replace(old,new,1)


def apply(plugin):
    root=Path(plugin)
    sources={}
    for rel,expected in PIN.items():
        raw=(root/rel).read_bytes()
        if blob(raw)!=expected:
            raise ValueError('Unexpected upstream blob; refusing patch: '+str(rel))
        sources[rel]=raw.replace(b'\r\n',b'\n')
    hp,cp,_=PIN
    header=sources[hp]; cpp=sources[cp]
    header=replace_once(header,b'#pragma once',b'#pragma once\n#define SPLATVIEWER_GUWINSTON_BINDING_MAPPING 1')
    header=replace_once(header,b'\tbool LoadFromPly(const FString& FilePath);',
        b'\tbool LoadFromPly(const FString& FilePath);\n'
        b'\t// Lab-only transient mapping: compressed index -> original input vertex.\n'
        b'\tvoid EnableLabSourceMapping(bool bEnable) { bLabKeepSourceMapping=bEnable; LabPackedToSource.Reset(); }\n'
        b'\tTArray<int32> TakeLabPackedToSource() { return MoveTemp(LabPackedToSource); }')
    header=replace_once(header,b'\tbool BuildCompressedDataFromRuntimeData();',
        b'\tbool bLabKeepSourceMapping=false;\n\tTArray<int32> LabPackedToSource;\n\tbool BuildCompressedDataFromRuntimeData();')
    cpp=replace_once(cpp,b'bool UGaussianSplatAsset::LoadFromPly(const FString& FilePath)\n{',
        b'bool UGaussianSplatAsset::LoadFromPly(const FString& FilePath)\n{\n    LabPackedToSource.Reset();')
    cpp=replace_once(cpp,b'bool UGaussianSplatAsset::BuildCompressedDataFromRuntimeData()\n{',
        b'bool UGaussianSplatAsset::BuildCompressedDataFromRuntimeData()\n{\n    LabPackedToSource.Reset();')
    cpp=replace_once(cpp,b'    CompressedSplatData = MoveTemp(NewCompressed);\n    return true;\n}',
        b'    if (bLabKeepSourceMapping) LabPackedToSource = MoveTemp(SortedIndices);\n'
        b'    CompressedSplatData = MoveTemp(NewCompressed);\n    return true;\n}')
    # All blob/anchor checks complete before writes. The lab copy is disposable.
    (root/hp).write_bytes(header)
    (root/cp).write_bytes(cpp)
    return {str(hp):blob(header),str(cp):blob(cpp)}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('plugin')
    for path,sha in apply(p.parse_args().plugin).items(): print(path,sha)
