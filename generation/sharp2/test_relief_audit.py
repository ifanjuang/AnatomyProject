import torch
import numpy as np
from types import SimpleNamespace
from relief_audit import audit


def geom(z):
    x=torch.arange(len(z),dtype=torch.float32);p=torch.stack((x,torch.zeros_like(x),z+10),-1)
    return SimpleNamespace(mean_vectors=p[None])


def test_curvature_loss_and_similarity_invariance():
    n=17;x=torch.arange(n,dtype=torch.float32)-8
    before=geom(.08*x.square());after=geom(torch.zeros_like(x));edge=torch.zeros((n,2),dtype=torch.uint8);edge[:-1,0]=5
    r,m=audit(before,after,[1,1,n],edge)
    for k in ('1','2','4'):
        assert r['bands'][k]['native_features']>0
        assert r['bands'][k]['reduced_features']==r['bands'][k]['native_features']
    scaled=SimpleNamespace(mean_vectors=before.mean_vectors*1.7)
    r,m=audit(before,scaled,[1,1,n],edge)
    for v in r['bands'].values():assert v['reduced_features']==0 and np.isclose(v['feature_angle_ratio_median'],1,atol=1e-5)


def test_occlusion_breaks_all_crossing_chains():
    x=torch.arange(17,dtype=torch.float32);z=torch.where(x<=8,torch.zeros_like(x),torch.full_like(x,3))
    before=geom(z);after=geom(z*0);edge=torch.zeros((17,2),dtype=torch.uint8);edge[:-1,0]=5;edge[8,0]=2
    r,m=audit(before,after,[1,1,17],edge)
    assert np.isnan(m['relief_native_turn_deg'][8:10,0]).all()
    for v in r['bands'].values():assert v['native_features']==0 and v['reduced_features']==0
