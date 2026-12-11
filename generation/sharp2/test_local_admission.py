import json
import numpy as np
import pytest
import torch
from camera_contract import intrinsics
from cross_source import depth_agreement
from local_admission import depth_admission,normal_admission
from multiband_fusion import fuse_multiband
from human_depth import load_guidance
from metric_integrity import digest


def scene(device='cpu'):
    d=torch.full((128,128),2.,device=device);a=torch.ones_like(d);K=d.new_tensor(intrinsics(150,d.shape))
    return d,a,K


def test_small_region_passes_global_but_not_local(tmp_path):
    d,a,K=scene();h=d*3;h[5:13,5:13]*=2
    global_report=depth_agreement(d,h,a);assert global_report['accepted']
    w,r=depth_admission(d,h,a,global_report['log_scale']);assert r['pixel_hard_rejected']==64 and r['rejected']==64
    assert (w[5:13,5:13]==0).all() and (w[30:,30:]==1).all()
    old,_=fuse_multiband(d,h,a,K,log_scale=global_report['log_scale']);assert old[8,8]>2.1
    p=tmp_path/'rgb';p.write_bytes(b'rgb');g=tmp_path/'human.npz';diag=tmp_path/'admission.npz'
    np.savez(g,depth=h.numpy(),alpha=a.numpy(),image_sha256=digest(p),convention='camera_z_m_aligned',reference_intrinsics=intrinsics(150,d.shape),reprojection_report=json.dumps({'accepted':True}))
    out,report=load_guidance(g,p,d.numpy(),150,fusion='multiband-guarded',local_diagnostics_path=diag)
    assert report['guidance_applied'] and report['local_admission']['rejected']==64
    np.testing.assert_array_equal(out,d.numpy());assert report['local_admission']['artifact']['sha256']==digest(diag)
    with np.load(diag,allow_pickle=False) as data:np.testing.assert_array_equal(data['depth_weight'],w.numpy())
    json.dumps(report,allow_nan=False)


def test_one_pixel_and_graph_no_leakage():
    d,a,K=scene();h=d.clone();h[50,50]*=1.3;h[80:100,80:100]*=1.05
    w,r=depth_admission(d,h,a,0.);assert w[50,50]==0 and r['pixel_hard_rejected']==1
    out,_=fuse_multiband(d,h,a,K,admission=w,log_scale=0.)
    assert torch.equal(out[40:60,40:60],d[40:60,40:60]) and out[90,90]>d[90,90]
    # Excluded data cannot seed any correction, even across a smooth edge.
    h=d.clone();h[40:50,40:50]*=1.06;w.fill_(1);w[40:50,40:50]=0
    out,_=fuse_multiband(d,h,a,K,admission=w,log_scale=0.);assert torch.equal(out,d)


def test_coherent_moderate_disagreement_attenuated():
    d,a,K=scene();h=d.clone();h[32:64,32:64]*=np.exp(.13)
    w,r=depth_admission(d,h,a,0.);assert 0<w[48,48]<.5 and w[100,100]==1 and r['attenuated']>0
    w2,_=depth_admission(d*7,h*7,a,0.);torch.testing.assert_close(w,w2,atol=1e-5,rtol=0)


def test_holes_and_mask_and_graph_cut():
    d,a,K=scene();d[:,64:]=4;h=d.clone();h[30:60,65:90]*=1.19;h[0,0]=float('nan');a[1,1]=0
    w,r=depth_admission(d,h,a,0.);assert w[0,0]==0 and w[1,1]==0
    assert (w[2:,:64]==1).all();assert r['context_rejected']>0
    out,_=fuse_multiband(d,h,a,K,admission=w,log_scale=0.);assert torch.equal(out[:,:64],d[:,:64])


def test_dense_normal_rejects_small_patch_and_unknown():
    d,a,K=scene();n=torch.zeros((*d.shape,3));n[...,2]=-1;n[50:54,50:54]=torch.tensor([1.,0.,0.]);n[90,90]=float('nan');w=torch.ones_like(d);w[10,10]=0
    allowed,r=normal_admission(d,d*3,a,n,K,w,batch=111)
    assert not allowed[50:54,50:54].any() and r['contradictory']==16
    assert not allowed[90,90] and not allowed[10,11] and not allowed[0].any() and allowed[70,70]
    other,_=normal_admission(d,d*3,a,n,K,w,batch=65536);assert torch.equal(allowed,other)


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_parity():
    d,a,K=scene();h=d.clone();h[50:54,50:54]*=2;n=torch.zeros((*d.shape,3));n[...,2]=-1
    w,r=depth_admission(d,h,a,0.);v,s=depth_admission(d.cuda(),h.cuda(),a.cuda(),0.)
    torch.testing.assert_close(w,v.cpu());assert r['rejected']==s['rejected']
    x,_=normal_admission(d,h,a,n,K,w);y,_=normal_admission(d.cuda(),h.cuda(),a.cuda(),n.cuda(),K.cuda(),v)
    assert torch.equal(x,y.cpu())
