from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import patch_guwinston_mapping as mapping


class MappingPatchTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root=Path(tmp.name)
        self.paths=list(mapping.PIN)
        self.header=(b'#pragma once\nclass UGaussianSplatAsset {\npublic:\n'
                     b'\tbool LoadFromPly(const FString& FilePath);\nprivate:\n'
                     b'\tbool BuildCompressedDataFromRuntimeData();\n};\n')
        self.cpp=(b'bool UGaussianSplatAsset::LoadFromPly(const FString& FilePath)\n{\n}\n'
                  b'bool UGaussianSplatAsset::BuildCompressedDataFromRuntimeData()\n{\n'
                  b'    CompressedSplatData = MoveTemp(NewCompressed);\n    return true;\n}\n')
        self.payload=[self.header,self.cpp,b'loader fixture']
        for p,data in zip(self.paths,self.payload):
            f=self.root/p; f.parent.mkdir(parents=True,exist_ok=True); f.write_bytes(data)
        self.pin={p:mapping.blob(data) for p,data in zip(self.paths,self.payload)}
    def test_patch(self):
        with patch.object(mapping,'PIN',self.pin):
            result=mapping.apply(self.root)
        h=(self.root/self.paths[0]).read_bytes(); c=(self.root/self.paths[1]).read_bytes()
        self.assertIn(b'SPLATVIEWER_GUWINSTON_BINDING_MAPPING 1',h)
        self.assertIn(b'LabPackedToSource = MoveTemp(SortedIndices)',c)
        self.assertEqual(len(result),2)
        with patch.object(mapping,'PIN',self.pin):
            with self.assertRaisesRegex(ValueError,'Unexpected upstream'): mapping.apply(self.root)
    def test_wrong_loader(self):
        (self.root/self.paths[2]).write_bytes(b'changed')
        with patch.object(mapping,'PIN',self.pin):
            with self.assertRaisesRegex(ValueError,'Unexpected upstream'): mapping.apply(self.root)
        self.assertEqual((self.root/self.paths[0]).read_bytes(),self.header)
    def test_crlf(self):
        self.assertEqual(mapping.blob(b'a\r\nb\r\n'),mapping.blob(b'a\nb\n'))

if __name__=='__main__': unittest.main()
