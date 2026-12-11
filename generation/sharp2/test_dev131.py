import json
import numpy as np
from PIL import Image
from metric_artifacts import record,atomic_manifest
from metric_colmap import spatial_seed
from refine_quality_gate import run_validated

def test_worker_artifacts(tmp_path):
    (tmp_path/'cache').mkdir(); (tmp_path/'PLY').mkdir()
    Image.new('RGB',(4,3)).save(tmp_path/'cache/a.png'); (tmp_path/'PLY/a.ply').write_bytes(b'ply')
    row=record(tmp_path,0,'a',np.ones((3,4)),10,dict(frame=3,native_height=6,native_width=8))
    assert row['intrinsics'][0][2]==1.5
    assert np.load(tmp_path/row['depth']).shape==(3,4)
    atomic_manifest(tmp_path/'metric_local.json',dict(views=[row])); assert json.loads((tmp_path/'metric_local.json').read_text())['views'][0]['source_frame']==3

def test_spatial_seed():
    p=np.zeros((100,3)); p[-1]=100
    ids=spatial_seed(p,np.arange(100),8)
    assert len(ids)<=8 and 99 in ids

def test_refine_candidate(tmp_path):
    a=tmp_path/'original.ply'; a.write_bytes(b'original'); c=tmp_path/'cameras.json'; c.write_text('{}')
    target=np.zeros((1,4,4,3))
    def prune(src,cam,out,prune_ratio):
        out.mkdir(); p=out/'point_cloud.ply'; p.write_text(str(prune_ratio)); return dict(output_ply=str(p))
    def render(p,cam): return target+.2 if p.read_bytes()==b'0.2' else target
    result=run_validated(a,c,tmp_path/'out',render,target,prune=prune)
    assert result['accepted'] and not result['promoted']; assert (tmp_path/'out/validated.ply').read_text()=='0.1'; assert a.read_bytes()==b'original'

def test_metric_job_rejects_mismatched_images(tmp_path):
    import pytest
    from multiview_pipeline import export
    (tmp_path/'metric_local.json').write_text(json.dumps({'views':[{'image':'a.png'}]}))
    c=tmp_path/'c.json'; c.write_text(json.dumps({'images':['b.png']}))
    with pytest.raises(ValueError,match='exact processed'): export('g',c,'e',tmp_path/'out',metric_job=tmp_path)
