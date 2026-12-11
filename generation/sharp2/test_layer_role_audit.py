import pytest
import torch
from camera_contract import intrinsics
from layer_role_audit import layer_moments,probe,summarize
from reference_raster import ReferenceRaster


def sample(z=(2.,4.),o=(.8,.9)):
    p=torch.tensor([[0.,0.,z[0]],[0.,0.,z[1]]]);q=p.new_tensor([[1,0,0,0]]*2);s=p[:,2,None].expand(-1,3)*.1
    k=p.new_tensor(intrinsics(10.,(3,3)));k[:2,2]+=.5
    return p,q,s,p.new_tensor(o),torch.tensor([False,True]),torch.eye(4),k,(3,3),ReferenceRaster()


def test_probe():assert probe(ReferenceRaster(),'cpu')['status']=='passed'


def test_relative_layer_position():
    m=layer_moments(*sample());assert m['signed_log_gap'][1,1].item()==pytest.approx(.693147,abs=1e-5)
    assert summarize(m)['layer1_behind_pixels']>=1
    m=layer_moments(*sample(z=(4.,2.),o=(.9,.8)));assert m['signed_log_gap'][1,1].item()==pytest.approx(-.693147,abs=1e-5)
    assert summarize(m)['layer1_in_front_pixels']>=1


def test_small_layer_mass_unknown():
    m=layer_moments(*sample(o=(.999,.001)));assert not m['both'][1,1];assert torch.isnan(m['signed_log_gap'][1,1])


def test_bad_labels_rejected():
    a=list(sample());a[4]=torch.zeros(2,dtype=torch.bool)
    with pytest.raises(ValueError):layer_moments(*a)


def test_bad_mass_rejected():
    class Bad:
        def __call__(self,*args,**kwargs):
            rgb,a,meta=ReferenceRaster()(*args,**kwargs);return rgb*2,a,meta
    a=list(sample());a[-1]=Bad()
    with pytest.raises(ValueError):layer_moments(*a)


def test_read_only_job_artifacts(tmp_path):
    from test_spatial_grade_audit import sealed_job
    from layer_role_audit import run
    from metric_integrity import digest
    from PIL import Image
    class FixtureBackend:
        version='fixture-only'
        def __call__(self,p,q,s,o,c,V,K,w,h,**kwargs):
            if len(p)==2:return ReferenceRaster()(p,q,s,o,c,V,K,w,h,**kwargs)
            # Artificial linear composition, only tests job I/O and bookkeeping.
            v=c.mean(0)*.95
            return v.expand(1,h,w,3),v.new_full((1,h,w,1),.95),{}
    job,ply,*_=sealed_job(tmp_path);native=job/'native_reference/000000.ply';before=[digest(x) for x in (ply,native)]
    out=tmp_path/'layers';r=run(job,out,max_pixels=128,device='cpu',backend=FixtureBackend());assert len(r['views'])==7;assert not r['geometry_published'];assert before==[digest(x) for x in (ply,native)]
    assert (out/'yaw_+00'/'contribution.png').exists()
    with Image.open(out/'yaw_+00'/'layer1.png') as im:assert im.mode=='RGB'
    with pytest.raises(ValueError,match='outside'):run(job,job/'bad',device='cpu',backend=FixtureBackend())
