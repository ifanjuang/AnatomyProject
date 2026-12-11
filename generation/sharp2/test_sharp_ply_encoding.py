from typing import NamedTuple
import numpy as np
import pytest
import torch
from sharp_ply_encoding import prepare, save, ENDPOINT_EPS

class G(NamedTuple):
    opacities: torch.Tensor
    mean_vectors: torch.Tensor

@pytest.mark.parametrize('dtype',[torch.float32,torch.float16,torch.bfloat16,torch.float64])
def test_endpoints_only(dtype):
    a=torch.tensor([[0,.01,.5,.9,1]],dtype=dtype)
    original=a.clone();g=G(a,torch.zeros(1,5,3))
    out,r=prepare(g)
    assert torch.equal(a,original) and out.mean_vectors is g.mean_vectors
    assert torch.equal(out.opacities[0,1:-1].double(),a[0,1:-1].double())
    assert r['zero']==r['one']==1
    assert (out.opacities.double()-a.double()).abs().max()==ENDPOINT_EPS
    assert torch.isfinite(torch.log(out.opacities/(1-out.opacities))).all()
    assert (torch.sigmoid(torch.logit(out.opacities)).double()-a.double()).abs().max()<=2e-7

@pytest.mark.parametrize('bad',[float('nan'),float('inf'),float('-inf'),-.01,1.01])
def test_reject_invalid(bad):
    g=G(torch.tensor([[.3,bad]]),torch.zeros(1,2,3))
    with pytest.raises(ValueError,match='Invalid SHARP opacity'):prepare(g)

def test_interior_unchanged():
    g=G(torch.tensor([[1e-10,.5,1-2**-23]]),torch.zeros(1,3,3))
    assert prepare(g)[0] is g and prepare(g)[1] is None

def test_writer_receives_only_export_copy(tmp_path):
    g=G(torch.tensor([[0.,.3,1.]]),torch.zeros(1,3,3));p=tmp_path/'a.ply'
    def writer(x,f,hw,path):
        assert f==100 and hw==(16,12) and path==p
        assert x.mean_vectors is g.mean_vectors
        torch.logit(x.opacities).numpy().astype('<f4').tofile(path)
    r=save(writer,g,100,(16,12),p)
    assert r['one']==1 and np.isfinite(np.fromfile(p,dtype='<f4')).all()
    assert g.opacities[0,0]==0 and g.opacities[0,2]==1

def test_native_manifest_endpoint_encoding(tmp_path):
    from native_reference import publish,verify
    from enhanced_ply import write
    from test_loss_aware_topology import state
    (tmp_path/'cache').mkdir()
    for suffix in ('png','npz'):(tmp_path/f'cache/000000.{suffix}').write_bytes(b'fixture')
    g=G(torch.tensor([[0.,1.]]),torch.zeros(1,2,3))
    def writer(x,f,hw,p):
        s=state(2);s['opacities']=x.opacities.numpy().ravel();write(p,s,f,hw[1],hw[0])
    r=publish(tmp_path,'000000',g,100.,(16,12),dict(grid_lhw=[2,1,1],native_global_scale=.85),writer)
    assert r['opacity_encoding']['one']==1 and verify(tmp_path,'000000')==r
    assert g.opacities.tolist()==[[0.,1.]]
