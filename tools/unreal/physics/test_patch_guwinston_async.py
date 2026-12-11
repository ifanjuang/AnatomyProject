"""Patch wiring tests. UE automation separately exercises the actual decoder."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import patch_guwinston_async as p
import patch_guwinston_radix as radix


def fixture():
    return {
        p.HEADER:b"#pragma once\nstruct FGaussianSplatCompressedData\n{\n};\n\tbool LoadFromPly(const FString& FilePath);\n",
        p.ASSET:b"""bool UGaussianSplatAsset::BuildCompressedDataFromRuntimeData()
{
        LogCompressedAttributeStats(this, *NewCompressed, LogScales, SHDataForStats, SortedIndices);
        *GetPathName(),
}
void UGaussianSplatAsset::CacheSerializedCompressedDataFromRuntimeData()
{}
""",
        p.LOADER_H:b"static bool Load(const FString& FilePath, FGaussianSplatData& OutData);",
        p.LOADER:b"""#include "HAL/FileManager.h"
bool FGaussianSplatPlyLoader::Load(const FString& FilePath, FGaussianSplatData& OutData)
{
        if (!FFileHelper::LoadFileToArray(FileData, *FilePath))
        {}
    // Parse the PLY header
    // Validate required properties
}
""",
    }


class AsyncPatchTests(unittest.TestCase):
    def test_worker_and_original_compression_path(self):
        out=p.transform(fixture())
        self.assertIn(b"SPLATVIEWER_GUWINSTON_ASYNC_PREPARATION",out[p.HEADER])
        self.assertIn(b"bool bLabImmutablePreparedPayload=false;",out[p.HEADER])
        self.assertIn(b"Packed->bLabImmutablePreparedPayload=true;",out[p.ASSET])
        self.assertIn(b"LabCompress(SplatData, CompressedSplatData, this)",out[p.ASSET])
        self.assertIn(b"LabCompress(Data,Packed,nullptr)",out[p.ASSET])
        self.assertIn(b"if (Owner) LogCompressedAttributeStats",out[p.ASSET])
        self.assertIn(b"bLabBounded=false",out[p.LOADER_H])
        self.assertIn(b"SPLATVIEWER_GUWINSTON_SOURCE_DIGEST 1",out[p.HEADER])
        self.assertIn(b"FGaussianSplatPlyLoader::Load(FilePath,*Data,true,ExpectedSourceDigest)",out[p.ASSET])
        self.assertIn(b"FBlake3::HashBuffer(FileData.GetData()",out[p.LOADER])
        self.assertLess(out[p.LOADER].index(b"FBlake3::HashBuffer(FileData.GetData()"),
                        out[p.LOADER].index(b"LabValidateVertexLayout(FileData,LabEnd,LabCount,LabStride)"))
        self.assertIn(b"512ll*1024*1024",out[p.LOADER])
        self.assertIn(b"LabValidateVertexLayout(FileData,LabEnd,LabCount,LabStride)",out[p.LOADER])
        self.assertIn(b"Header.BytesPerVertex=LabStride",out[p.LOADER])
        self.assertIn(b"C != '\\n'",out[p.LOADER])

    def test_combined_mapping_and_disjoint_radix(self):
        src=fixture()
        src[p.HEADER]+=b"\tbool BuildCompressedDataFromRuntimeData();\n"
        src[p.ASSET]=b"bool UGaussianSplatAsset::LoadFromPly(const FString& FilePath)\n{\n}\n"+src[p.ASSET]
        src[p.ASSET]=src[p.ASSET].replace(b"        *GetPathName(),\n}",b"        *GetPathName(),\n    CompressedSplatData = MoveTemp(NewCompressed);\n    return true;\n}")
        out=p.transform(src,with_mapping=True)
        self.assertIn(b"SPLATVIEWER_GUWINSTON_BINDING_MAPPING 1",out[p.HEADER])
        self.assertIn(b"PackedToSource=nullptr, const FString* ExpectedSourceDigest=nullptr",out[p.HEADER])
        self.assertIn(b"*PackedToSource=MoveTemp(SortedIndices)",out[p.ASSET])
        self.assertIn(b"LabCompress(Data,Packed,nullptr,PackedToSource)",out[p.ASSET])
        self.assertIn(b"bLabKeepSourceMapping?&LabPackedToSource:nullptr",out[p.ASSET])
        self.assertEqual(out[p.ASSET].count(b"static bool LabCompress("),1)
        self.assertNotIn(b"SPLATVIEWER_GUWINSTON_BINDING_MAPPING",p.transform(src)[p.HEADER])
        self.assertFalse(set(map(str,p.PIN)) & set(map(str,radix.PIN)))
        # A missing combined-mode anchor must abort before writing any file.
        with self.assertRaises(ValueError):
            p.transform(fixture(),with_mapping=True)

    def test_fail_closed_before_writes(self):
        sources=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for rel,data in sources.items():
                target=root/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)
            pins={rel:p.blob(data) for rel,data in sources.items()}
            changed=p.LOADER
            (root/changed).write_bytes(sources[changed]+b"\n// changed")
            with patch.object(p,"PIN",pins):
                with self.assertRaises(ValueError):
                    p.apply(root)
                for rel,data in sources.items():
                    self.assertEqual((root/rel).read_bytes(),data+(b"\n// changed" if rel==changed else b""))
                (root/changed).write_bytes(sources[changed])
                result=p.apply(root)
                self.assertEqual(len(result),4)
                with self.assertRaises(ValueError):
                    p.apply(root)
