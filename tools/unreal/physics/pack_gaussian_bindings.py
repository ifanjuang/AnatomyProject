"""Experimental diagnostic extension of .sphys; no independent runtime format.
Append source-order face IDs without changing existing physics chunks or appearance.
The renderer must independently verify its source-to-buffer permutation.
"""
import argparse
import json
import math
import os
from pathlib import Path
import tempfile

import numpy as np
from qualify_asset import digest, read_json
from sphysics.workers.runtime_pack import HEADER_STRUCT, HEADER_SIZE, ALIGNMENT, align_up

DTYPES = {'i32':'<i4','u8':'u1','f32':'<f4','f16':'<f2'}
MAX_CONTAINER_BYTES = 2**31-1  # Current UE reader uses TArray<uint8>.


def read_container(path, magic, schema):
    path=Path(path); size=path.stat().st_size
    with path.open('rb') as f:
        header=f.read(HEADER_SIZE)
        if len(header)!=HEADER_SIZE:
            raise ValueError('Short runtime header')
        m,v,e,length,offset,n,data,reserved=HEADER_STRUCT.unpack(header)
        if (m!=magic or v!=1 or e!=0x01020304 or length!=size or size>MAX_CONTAINER_BYTES
                or data!=HEADER_SIZE or offset%ALIGNMENT or not data<=offset<=size
                or not 0<n<=64*1024*1024 or offset+n!=size):
            raise ValueError('Invalid runtime header')
        f.seek(offset); root=json.loads(f.read(n).decode('utf-8'))
    if root.get('schema')!=schema or not isinstance(root.get('chunks'),list):
        raise ValueError('Invalid runtime schema')
    chunks={}; ranges=[]
    for item in root['chunks']:
        name=item['name']; dtype=item['dtype']; shape=item['shape']; pos=item['offset']; nb=item['nbytes']
        if (not isinstance(name,str) or not name or name.casefold() in chunks or dtype not in DTYPES
                or not isinstance(shape,list) or any(type(i) is not int or i<0 for i in shape)
                or type(pos) is not int or type(nb) is not int or pos%ALIGNMENT or not data<=pos<=offset
                or nb<0 or pos+nb>offset or math.prod(shape)*np.dtype(DTYPES[dtype]).itemsize!=nb):
            raise ValueError('Invalid or duplicate chunk: '+str(name))
        chunks[name.casefold()]=item
        if nb: ranges.append((pos,pos+nb))
    ranges.sort()
    if any(b[0]<a[1] for a,b in zip(ranges,ranges[1:])):
        raise ValueError('Overlapping runtime chunks')
    return root,chunks,offset


def read_chunk(path,chunks,name):
    c=chunks[name]
    if not c['nbytes']:
        return np.empty(c['shape'],DTYPES[c['dtype']])
    return np.memmap(path,mode='r',dtype=DTYPES[c['dtype']],offset=c['offset'],shape=tuple(c['shape']))


def valid_sha(v):
    return isinstance(v,str) and len(v)==64 and all(ch in '0123456789abcdef' for ch in v)


def pack(base, appearance, geometry, proxy, report, output, *, allow_mock=False):
    base,appearance,geometry,proxy,report,output=map(Path,(base,appearance,geometry,proxy,report,output))
    if output.exists() or output.is_symlink(): raise FileExistsError(output)
    binding=report.parent/'binding_diagnostics.npz'
    paths=dict(base=base,appearance=appearance,geometry=geometry,proxy=proxy,report=report,binding=binding)
    hashes={k:digest(p) for k,p in paths.items()}
    a,_,_=read_container(appearance,b'SAPP0001','humanasset.appearance.v1')
    b,chunks,end=read_container(base,b'SPHYS001','sphysics.runtime.v1')
    q=read_json(report)
    if (q.get('schema')!='gs.qualify_report.v1' or q.get('accepted') is not True
            or q.get('runtime_cache') is not False or q.get('geometry_kind')!='ply'
            or geometry.suffix.lower()!='.ply'
            or not (q.get('renderer')=='gsplat' or allow_mock and q.get('renderer')=='mock')):
        raise ValueError('Accepted PLY qualification report required')
    source=q['input_sha256']['image']
    if (not valid_sha(source) or q['input_sha256']['geometry']!=hashes['geometry']
            or q['input_sha256']['proxy']!=hashes['proxy']
            or q['output_sha256']['binding_diagnostics.npz']!=hashes['binding']
            or b['source']['sha256']!=source or a['source']['sha256']!=source
            or b['appearance']['sha256']!=hashes['appearance']
            or a['native_geometry']['sha256']!=hashes['geometry']):
        raise ValueError('Asset provenance mismatch')
    lock=b['scale']; alock=a['scale']; scale_hash=lock.get('scale_hash')
    if (lock.get('locked') is not True or alock.get('locked') is not True
            or not valid_sha(scale_hash) or alock.get('scale_hash')!=scale_hash):
        raise ValueError('Scale lock mismatch')
    global_scale=float(lock['global_scale_factor'])
    if (not np.isfinite(global_scale) or global_scale<=0
            or not np.isclose(global_scale,float(alock['global_scale_factor']),rtol=1e-8,atol=0)
            or not np.isclose(global_scale,float(q['target_scale_lock']),rtol=1e-8,atol=0)):
        raise ValueError('Scale factor mismatch')
    if 'gaussian_binding' in b or any(name.startswith('gaussian.') for name in chunks):
        raise ValueError('Base already contains Gaussian extension')
    for name in ('body_surface','body_faces'):
        key='physics.'+name
        if key not in chunks: raise ValueError('Missing base body chunk: '+key)
        actual=read_chunk(base,chunks,key)
        with np.load(proxy,allow_pickle=False) as archive:
            original=archive[name]
            expected_dtype='<f4' if name=='body_surface' else '<i4'
            if (actual.dtype!=np.dtype(expected_dtype) or actual.ndim!=2 or actual.shape[1]!=3
                    or actual.shape!=original.shape or not np.array_equal(actual,original)):
                raise ValueError('Base body differs from qualified proxy: '+name)
        if name=='body_surface':
            if not np.isfinite(actual).all() or not len(actual): raise ValueError('Invalid body vertices')
            vertex_count=len(actual)
        else:
            if not len(actual) or np.any(actual<0) or np.any(actual>=vertex_count):
                raise ValueError('Invalid body faces')
            face_count=len(actual)
        del actual
    count=q['gaussian_count']
    if type(count) is not int or not 0<count<2**31: raise ValueError('Invalid Gaussian count')
    with np.load(binding,allow_pickle=False) as archive:
        ids,admitted=archive['face_ids'],archive['admitted']
        if (ids.shape!=(count,) or ids.dtype.kind!='i' or admitted.shape!=(count,)
                or admitted.dtype!=np.bool_ or np.any(ids< -1) or np.any(ids>=face_count)
                or not np.array_equal(ids>=0,admitted) or not admitted.any()
                or int(admitted.sum())!=q['binding_count']):
            raise ValueError('Invalid source-order face assignments')
        owners=np.ascontiguousarray(ids,dtype='<i4')
    s=float(q['scale']); R=np.asarray(q['rotation'],float); t=np.asarray(q['translation_m'],float)
    if (not np.isfinite(s) or s<=0 or R.shape!=(3,3) or t.shape!=(3,)
            or not np.isfinite(R).all() or not np.isfinite(t).all()
            or not np.allclose(R.T@R,np.eye(3),atol=1e-8,rtol=0)
            or not np.isclose(np.linalg.det(R),1.,atol=1e-8,rtol=0)):
        raise ValueError('Invalid qualified source-to-locked similarity')
    b['gaussian_binding']=dict(schema='gs.surface_binding.v1',diagnostic_only=True,
        source_order='ply_vertex',source_geometry_sha256=hashes['geometry'],
        proxy_sha256=hashes['proxy'],qualification_sha256=hashes['report'],
        base_physics_sha256=hashes['base'],binding_diagnostics_sha256=hashes['binding'],
        gaussian_count=count,bound_count=int(admitted.sum()),renderer=q['renderer'],
        source_frame='opencv_camera_m',target_frame='scale_locked_opencv_camera_m',
        source_to_locked=dict(scale=s,rotation=R.tolist(),translation_m=t.tolist()))
    temp=None
    try:
        # Keep existing binary offsets intact. Stream the original data prefix.
        with tempfile.NamedTemporaryFile(dir=output.parent,delete=False) as f:
            temp=Path(f.name)
            with base.open('rb') as inp:
                remaining=end
                while remaining:
                    data=inp.read(min(remaining,8*1024*1024))
                    if not data: raise ValueError('Truncated base data')
                    f.write(data); remaining-=len(data)
            offset=align_up(f.tell()); f.write(bytes(offset-f.tell()))
            f.write(memoryview(owners).cast('B'))
            b['chunks'].append(dict(name='gaussian.binding_face',dtype='i32',
                shape=[count],offset=offset,nbytes=owners.nbytes,alignment=ALIGNMENT))
            mo=align_up(f.tell()); f.write(bytes(mo-f.tell()))
            raw=json.dumps(b,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
            f.write(raw); size=f.tell()
            if size>MAX_CONTAINER_BYTES: raise ValueError('Extended container exceeds current UE reader limit')
            f.seek(0); f.write(HEADER_STRUCT.pack(b'SPHYS001',1,0x01020304,size,mo,len(raw),HEADER_SIZE,bytes(16)))
            f.flush(); os.fsync(f.fileno())
        read_container(temp,b'SPHYS001','sphysics.runtime.v1')
        if any(digest(paths[k])!=v for k,v in hashes.items()):
            raise ValueError('Input changed during packing')
        # Atomic no-overwrite publication on the same filesystem (NTFS/ext4).
        os.link(temp,output)
    finally:
        if temp is not None: temp.unlink(missing_ok=True)
    return b['gaussian_binding']


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('base','appearance','geometry','proxy','report','output'): p.add_argument(key)
    a=p.parse_args()
    print(json.dumps(pack(a.base,a.appearance,a.geometry,a.proxy,a.report,a.output),indent=2))
