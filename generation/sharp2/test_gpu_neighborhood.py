import numpy as np
import pytest
import torch
from gpu_neighborhood import neighborhood_evidence,select_queries
from overlap_neighborhood import overlap_neighborhood
from adaptive_confidence import _rotation


def fixture():
    g=torch.Generator().manual_seed(7)
    p=torch.randn(60,3,generator=g,dtype=torch.float64)*.1
    s=torch.exp(torch.randn(60,3,generator=g,dtype=p.dtype)*.9-4)
    q=torch.randn(60,4,generator=g,dtype=p.dtype);q=q/q.norm(dim=1,keepdim=True)
    return p,s,q,torch.arange(len(p))


def test_exact_reference():
    p,s,q,ids=fixture();r=neighborhood_evidence(p,s,q,ids,batch=11)
    root=_rotation(q)*s[:,None,:];cov=root@root.transpose(1,2)
    counts=np.zeros(len(p),dtype=int)
    for edges,trunc in overlap_neighborhood(p.numpy(),cov.numpy(),k=len(p)):
        np.add.at(counts,edges[0],1)
        assert not trunc.any()
    assert r['neighborhood_complete'].all()
    np.testing.assert_array_equal(r['neighborhood_overlap_count'],counts)


def test_budget_and_layers():
    p=torch.tensor([[0.,0.,0.],[.001,0.,0.],[0.,0.,.002],[0.,0.,.003]])
    s=torch.full_like(p,.01);q=torch.tensor([[1.,0.,0.,0.]]).repeat(4,1)
    normals=torch.tensor([[0.,0.,1.],[0.,0.,-1.],[1.,0.,0.],[0.,0.,1.]])
    r=neighborhood_evidence(p,s,q,torch.tensor([0]),normals=normals)
    assert r['neighborhood_overlap_count'].tolist()==[3,-1,-1,-1]
    assert r['neighborhood_normal_compatible_count'][0]==2
    assert r['neighborhood_mean_normal_separation'][0].item()==pytest.approx(.0015)
    r=neighborhood_evidence(p,s,q,torch.tensor([0]),max_candidates=2)
    assert not r['neighborhood_complete'][0] and r['neighborhood_overlap_count'][0]==-1
    assert torch.isnan(r['neighborhood_min_pooled_distance'][0])


def test_query_selection():
    assert select_queries(torch.tensor([10.,1.,0.,2.]),torch.tensor([9.,2.,9.,1.]),limit=2).tolist()==[0,1]


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_parity():
    a=fixture();r=neighborhood_evidence(*a);g=neighborhood_evidence(*(v.cuda() for v in a))
    for k in r:torch.testing.assert_close(r[k],g[k].cpu(),equal_nan=True)


def test_large_neighbor_small_query_and_separate_sources():
    p=torch.tensor([[0.,0.,2.],[.3,0.,2.],[0.,0.,2.001]],dtype=torch.float32)
    s=torch.tensor([[.001,.001,.001],[.2,.001,.001],[.001,.001,.001]])
    q=torch.tensor([[1.,0.,0.,0.]]).repeat(3,1)
    normal=torch.tensor([[0.,0.,1.],[0.,0.,1.],[0.,0.,1.]])
    ext=normal.clone();ext[1]=float('nan');ext[2]=torch.tensor([1.,0.,0.])
    r=neighborhood_evidence(p,s,q,torch.tensor([0]),normals=normal,normal_sources={'external':ext})
    assert r['neighborhood_overlap_count'][0]==2
    assert r['neighborhood_normal_compatible_count'][0]==2
    assert r['neighborhood_external_normal_observed_count'][0]==1
    assert r['neighborhood_external_normal_compatible_count'][0]==0
    assert r['neighborhood_depth_normal_observed_count'][0]==0


def test_ill_conditioned_unknown_and_batch_invariance():
    p,s,q,ids=fixture();a=neighborhood_evidence(p,s,q,ids,batch=1);b=neighborhood_evidence(p,s,q,ids,batch=64)
    for k in a:torch.testing.assert_close(a[k],b[k],equal_nan=True)
    p=torch.tensor([[0.,0.,0.],[.001,0.,0.]])
    s=torch.tensor([[1.,1.,1e-9],[1.,1.,1e-9]])
    q=torch.tensor([[1.,0.,0.,0.]]).repeat(2,1)
    r=neighborhood_evidence(p,s,q,torch.arange(2))
    assert not r['neighborhood_complete'].any()


def test_tangent_vs_parallel_layers_and_complexity_selection():
    p=torch.tensor([[0.,0.,2.],[.004,0.,2.],[0.,0.,2.0035]],dtype=torch.float64)
    s=torch.tensor([[.01,.01,.001]]*3,dtype=p.dtype);q=torch.tensor([[1.,0.,0.,0.]]*3,dtype=p.dtype)
    n=torch.tensor([[0.,0.,1.]]*3,dtype=p.dtype)
    r=neighborhood_evidence(p,s,q,torch.tensor([0]),normals=n)
    assert r['neighborhood_overlap_count'][0]==2
    assert r['neighborhood_tangent_compatible_count'][0]==1
    assert r['neighborhood_parallel_separated_count'][0]==1
    v=torch.ones(5);error=torch.tensor([10.,9.,8.,7.,0.]);c=torch.tensor([0.,0.,0.,0.,.9])
    assert 4 in select_queries(v,error,limit=3,complexity=c)
