import pytest
import torch
from graph_multigrid import Level
from robust_fusion import _pcg, solve
from fusion_presets import resolve


def graph(h=17,w=23,device='cpu'):
    g=torch.Generator().manual_seed(17)
    a=(torch.rand(h,w,generator=g,dtype=torch.float64)+.5).to(device)
    x=(100*torch.rand(h,w-1,generator=g,dtype=a.dtype)).to(device)
    y=(100*torch.rand(h-1,w,generator=g,dtype=a.dtype)).to(device)
    x[:,w//2]=0;y[3,4:7]=0
    return a,x,y


def test_exact_galerkin_odd_mask_and_adjoint():
    a,x,y=graph();L=Level(a,x,y)
    while L.child:
        q=torch.randn_like(L.child.anchor)*L.mask
        f=torch.randn_like(L.anchor)
        torch.testing.assert_close(L.restrict(L.matvec(L.prolong(q))),L.child.matvec(q),atol=1e-10,rtol=1e-10)
        torch.testing.assert_close((L.prolong(q)*f).sum(),(q*L.restrict(f)).sum(),atol=1e-10,rtol=1e-10)
        L=L.child


def test_symmetric_positive_preconditioner():
    L=Level(*graph());g=torch.Generator().manual_seed(5)
    u=torch.randn(L.anchor.shape,generator=g,dtype=L.anchor.dtype);v=torch.randn(L.anchor.shape,generator=g,dtype=L.anchor.dtype)
    bu,bv=L.cycle(u),L.cycle(v)
    torch.testing.assert_close((u*bv).sum(),(v*bu).sum(),atol=1e-10,rtol=1e-10)
    assert (u*bu).sum()>0


def test_isolation_for_every_cycle_and_solve():
    a,x,y=graph();L=Level(torch.ones_like(a),x,y);rhs=torch.ones_like(a);rhs[:,12:]=0
    assert torch.count_nonzero(L.cycle(rhs)[:,12:])==0
    out,r=_pcg(rhs,x,y,torch.zeros_like(rhs),256,1e-10)
    assert r['converged'];assert torch.count_nonzero(out[:,12:])==0


def test_matches_independent_sparse_solution():
    import numpy as np
    from scipy.sparse import coo_matrix,eye
    from scipy.sparse.linalg import spsolve
    a,x,y=graph();h,w=a.shape;ids=np.arange(h*w).reshape(h,w)
    i=np.r_[ids[:,:-1].ravel(),ids[:-1].ravel()];j=np.r_[ids[:,1:].ravel(),ids[1:].ravel()];v=np.r_[x.numpy().ravel(),y.numpy().ravel()]
    A=eye(h*w,format='csr')+coo_matrix((np.r_[v,v,-v,-v],(np.r_[i,j,i,j],np.r_[i,j,j,i])),shape=(h*w,h*w)).tocsr()
    rhs=torch.randn_like(a);expected=torch.from_numpy(spsolve(A,rhs.numpy().ravel()).reshape(h,w))
    out,r=_pcg(rhs,x,y,torch.zeros_like(rhs),256,1e-10);assert r['converged'],r
    torch.testing.assert_close(out,expected,rtol=1e-7,atol=1e-8)


def test_fp32_512_convergence_and_reference_agreement():
    n=512;d=torch.full((n,n),2.);a=torch.ones_like(d);K=d.new_tensor([[n,0,(n-1)/2],[0,n,(n-1)/2],[0,0,1]])
    normals=d.new_zeros(n,n,3);normals[...,0]=.2;normals[...,2]=-1
    p=resolve()['settings'];out,r=solve(d,d,a,K,a,0,p,normals=normals)
    ref,s=solve(d,d,a,K,a,0,{**p,'preconditioner':'jacobi','iterations':1024},normals=normals)
    assert r['guidance_applied'] and s['guidance_applied'];assert r['pcg'][0]['iterations']<s['pcg'][0]['iterations']/5
    torch.testing.assert_close(out,ref,rtol=1e-5,atol=1e-5)


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_cuda_multilevel_parity():
    a,x,y=graph();rhs=torch.randn_like(a);zero=torch.zeros_like(a)
    out,r=_pcg(rhs,x,y,zero,256,1e-9)
    other,s=_pcg(rhs.cuda(),x.cuda(),y.cuda(),zero.cuda(),256,1e-9)
    assert r['converged'] and s['converged'];torch.testing.assert_close(out,other.cpu(),rtol=1e-7,atol=1e-8)
