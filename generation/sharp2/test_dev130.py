import numpy as np
from PIL import Image
from metric_colmap import write_candidate
from refine_quality_gate import compare

def test_seed(tmp_path):
    Image.new('RGB',(2,2)).save(tmp_path/'a.png')
    v=np.zeros(2,dtype=[(k,'f4') for k in ('x','y','z','f_dc_0','f_dc_1','f_dc_2')]);v['z']=2
    assert write_candidate(tmp_path/'out',[{'image':'a.png'}],[(np.ones((2,2)),np.eye(3),np.eye(4))],tmp_path,fused=v)
    raw=(tmp_path/'out/sparse/0/points3D.ply').read_bytes(); assert b'element vertex 2\n' in raw
    assert len(raw.split(b'end_header\n')[1])==30

def test_gate():
    t=np.zeros((2,4,4,3));a=t+.1;b=a.copy();b[1]=.2
    assert compare(a,a,t)['accepted']
    assert not compare(a,b,t)['accepted']
