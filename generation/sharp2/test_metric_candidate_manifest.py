import json
import numpy as np
import pytest
from PIL import Image
from metric_candidate_manifest import build
from metric_colmap import write_candidate
from real_view_fusion import classify_metric


def test_manifest_and_colmap(tmp_path):
    K=[[10,0,2],[0,10,2],[0,0,1]]; T=np.eye(4); U=T.copy(); U[0,3]=2
    rows=[]
    for i in range(2):
        (tmp_path/f'{i}.ply').touch(); np.save(tmp_path/f'{i}.npy',np.ones((5,5))); Image.new('RGB',(5,5)).save(tmp_path/f'{i}.png')
        rows.append(dict(index=i,ply=f'{i}.ply',depth=f'{i}.npy',image=f'{i}.png',intrinsics=K))
    source=tmp_path/'source.json'; source.write_text(json.dumps(dict(frame='metric_camera_z_m',views=rows)))
    graph=dict(accepted=True,anchor=0,camera_to_world={'0':T.tolist(),'1':U.tolist()})
    m=build(source,graph,tmp_path/'manifest.json'); assert m['views'][1]['camera_to_world'][0][3]==2
    assert write_candidate(tmp_path/'candidate',m['views'],[(np.ones((5,5)),np.array(K),v) for v in (T,U)],tmp_path)
    lines=(tmp_path/'candidate/sparse/0/images.txt').read_text().splitlines(); assert float(lines[2].split()[5])==-2
    graph['accepted']=False
    with pytest.raises(ValueError): build(source,graph,tmp_path/'bad.json')


def test_depth_edge_unknown():
    K=np.eye(3); d=np.array([[1.,3.],[1.,3.]])
    assert classify_metric([[1.,0.,2.]],d,K,np.eye(4))[0]==0


def test_smooth_subpixel_depth():
    d=np.array([[2.,2.02],[2.,2.02]])
    assert classify_metric([[1.005,0.,2.01]],d,np.eye(3),np.eye(4))[0]==1
