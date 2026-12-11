import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from pack_gaussian_bindings import pack,read_container,read_chunk
from qualify_asset import digest
from sphysics.workers.runtime_pack import HEADER_STRUCT,align_up


def container(path,magic,root,arrays=()):
    chunks=[]
    with path.open('wb') as f:
        f.write(bytes(64))
        for name,value,code in arrays:
            pos=align_up(f.tell()); f.write(bytes(pos-f.tell())); f.write(value.tobytes())
            chunks.append(dict(name=name,dtype=code,shape=list(value.shape),offset=pos,nbytes=value.nbytes))
        root=dict(root,chunks=chunks)
        pos=align_up(f.tell()); f.write(bytes(pos-f.tell()))
        raw=json.dumps(root).encode(); f.write(raw); size=f.tell()
        f.seek(0); f.write(HEADER_STRUCT.pack(magic,1,0x01020304,size,pos,len(raw),64,bytes(16)))


class PackTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root=Path(tmp.name)
        self.base=self.root/'base.sphys'; self.appearance=self.root/'asset.sapp'
        self.geometry=self.root/'asset.ply'; self.proxy=self.root/'proxy.npz'
        self.report=self.root/'report.json'; self.binding=self.root/'binding_diagnostics.npz'; self.output=self.root/'out.sphys'
        self.geometry.write_bytes(b'synthetic identity fixture; not a parsed PLY')
        self.body=np.array([[0,0,1],[1,0,1],[0,1,1]],dtype='<f4')
        self.faces=np.array([[0,1,2]],dtype='<i4')
        np.savez(self.proxy,body_surface=self.body,body_faces=self.faces)
        self.source='a'*64; self.lock=dict(locked=True,scale_hash='b'*64,global_scale_factor=1.5)
        container(self.appearance,b'SAPP0001',dict(schema='humanasset.appearance.v1',
            source=dict(sha256=self.source),scale=self.lock,native_geometry=dict(sha256=digest(self.geometry))))
        self.write_base(self.body)
        self.write_report([0,-1,0])
    def write_base(self,body):
        container(self.base,b'SPHYS001',dict(schema='sphysics.runtime.v1',source=dict(sha256=self.source),
            scale=self.lock,appearance=dict(sha256=digest(self.appearance))),
            [('physics.body_surface',body,'f32'),('physics.body_faces',self.faces,'i32')])
    def write_report(self,ids):
        ids=np.asarray(ids,dtype=np.int64)
        np.savez(self.binding,face_ids=ids,admitted=ids>=0)
        q=dict(schema='gs.qualify_report.v1',accepted=True,runtime_cache=False,renderer='mock',geometry_kind='ply',
            input_sha256=dict(image=self.source,geometry=digest(self.geometry),proxy=digest(self.proxy)),
            output_sha256={'binding_diagnostics.npz':digest(self.binding)},target_scale_lock=1.5,
            gaussian_count=len(ids),binding_count=int((ids>=0).sum()),scale=2.,rotation=np.eye(3).tolist(),translation_m=[.1,0,0])
        self.report.write_text(json.dumps(q))
    def run_pack(self,**kw):
        return pack(self.base,self.appearance,self.geometry,self.proxy,self.report,self.output,**kw)
    def test_roundtrip(self):
        before=digest(self.base)
        m=self.run_pack(allow_mock=True)
        self.assertTrue(m['diagnostic_only']); self.assertEqual(m['gaussian_count'],3)
        root,chunks,_=read_container(self.output,b'SPHYS001','sphysics.runtime.v1')
        self.assertEqual(root['gaussian_binding'],m)
        np.testing.assert_array_equal(read_chunk(self.output,chunks,'gaussian.binding_face'),[0,-1,0])
        np.testing.assert_array_equal(read_chunk(self.output,chunks,'physics.body_surface'),self.body)
        self.assertEqual(chunks['gaussian.binding_face']['nbytes'],12)
        self.assertEqual(digest(self.base),before)
        with self.assertRaises(FileExistsError): self.run_pack(allow_mock=True)
    def test_mock_disabled(self):
        with self.assertRaisesRegex(ValueError,'Accepted PLY'): self.run_pack()
    def test_geometry_identity(self):
        self.geometry.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'provenance'): self.run_pack(allow_mock=True)
    def test_proxy_identity(self):
        self.write_base(self.body+1)
        with self.assertRaisesRegex(ValueError,'differs'): self.run_pack(allow_mock=True)
    def test_invalid_face(self):
        self.write_report([1,-1,0])
        with self.assertRaisesRegex(ValueError,'assignments'): self.run_pack(allow_mock=True)
    def test_bad_report_hash(self):
        self.binding.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'provenance'): self.run_pack(allow_mock=True)

if __name__=='__main__': unittest.main()
