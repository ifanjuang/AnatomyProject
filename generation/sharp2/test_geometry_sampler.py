import pytest
import torch
from geometry_sampler import GeometrySampler


def test_inverse_depth_plane_and_affine():
    y,x=torch.meshgrid(torch.arange(9,dtype=torch.float64),torch.arange(13,dtype=torch.float64),indexing='ij')
    d=1/(.4+.006*x+.004*y)
    a=[[.5,0,.25],[0,.5,.5]]
    uv=torch.tensor([[3.,5.],[0.,0.],[8.2,9.1]],dtype=d.dtype)
    q=GeometrySampler(d,a).sample(uv)
    torch.testing.assert_close(q['depth'],1/(.4+.006*(uv[:,0]*.5+.25)+.004*(uv[:,1]*.5+.5)))
    assert q['valid'].all()


def test_edges_missing_and_exact_pixels():
    d=torch.tensor([[2.,2.,4.],[2.,float('nan'),4.]])
    q=GeometrySampler(d,[[1,0,0],[0,1,0]]).sample(torch.tensor([[1.5,0.],[0.,0.],[.5,.5],[2.,1.],[-.01,0.],[float('nan'),0.]]))
    assert q['valid'].tolist()==[False,True,False,True,False,False]
    assert q['supported'][0] and not q['supported'][2]
    assert q['depth'][1]==2 and q['depth'][3]==4


def test_normal_disagreement_and_alpha():
    d=torch.ones((2,2));a=torch.ones_like(d);n=torch.zeros((2,2,3));n[...,2]=-1;n[0,1,2]=1
    s=GeometrySampler(d,[[1,0,0],[0,1,0]],alpha=a,normals=n)
    q=s.sample(torch.tensor([[.5,0.],[0.,0.],[.5,1.]]))
    assert q['valid'].all() and q['normal_valid'].tolist()==[False,True,True]
    a[1,1]=.5
    s=GeometrySampler(d,[[1,0,0],[0,1,0]],alpha=a,normals=n)
    assert not s.sample(torch.tensor([[.5,1.]]))['valid'].item()


def test_batches_and_singleton():
    d=torch.ones((1,5));s=GeometrySampler(d,[[1,0,0],[0,1,0]])
    a=s.raster((1,5),batch=2);b=s.raster((1,5),batch=20)
    for k in a:torch.testing.assert_close(a[k],b[k],equal_nan=True)


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_parity():
    d=torch.ones(7,9);d[:,4:]=2;uv=torch.rand(200,2)*5
    a=[[1,0,0],[0,1,0]]
    q=GeometrySampler(d,a).sample(uv);r=GeometrySampler(d.cuda(),a).sample(uv.cuda())
    for k in q:torch.testing.assert_close(q[k],r[k].cpu(),equal_nan=True)


def test_raw_handoff_preserves_depth_edge(tmp_path):
    import numpy as np
    from PIL import Image
    from metric_integrity import digest
    from sapiens_guidance import prepare
    import json
    p=np.zeros((4,4,3),np.float32);p[...,2]=2;p[:,2:,2]=4
    im=tmp_path/'image.png';Image.new('RGB',(7,7)).save(im)
    raw=tmp_path/'raw.npz';out=tmp_path/'out.npz'
    np.savez(raw,points=p,alpha=np.ones((4,4)),rgb_to_map=[[.5,0,0],[0,.5,0]],axes=np.eye(3),metres_per_unit=1,convention='camera_xyz_explicit',image_sha256=digest(im))
    prepare(raw,im,out)
    with np.load(out) as d:
        assert np.isnan(d['depth'][:,3]).all() and (d['depth'][:,:3]==2).all() and (d['depth'][:,4:]==4).all()
        report=json.loads(d['sampling_report'].item());assert report['rejected_discontinuity_pixels']==7


def test_xyz_native_grid_sampling():
    d=torch.full((9,13),2.);k=d.new_tensor([[12,0,6],[0,12,4],[0,0,1]])
    s=GeometrySampler(d,[[.5,0,0],[0,.5,0]])
    q=s.sample_xyz(torch.tensor([[0.,0.,2.],[0.,0.,-2.],[100.,0.,2.]]),k)
    assert q['valid'].tolist()==[True,False,False] and q['depth'][0]==2
