import pytest
import torch
from types import SimpleNamespace
from raster_backend import RasterBackend
from sparse_raster import SparseColorRaster


def projection():
    return dict(n_cameras=1,n_batches=1,width=7,height=5,tile_size=4,tile_width=2,tile_height=2,
                means2d=torch.zeros(2,2),conics=torch.ones(2,3),opacities=torch.tensor([.4,.6]),
                radii=torch.ones(2,2,dtype=torch.int32),depths=torch.tensor([2.,3.]),
                gaussian_ids=torch.tensor([2,0]),camera_ids=torch.zeros(2,dtype=torch.long))


def fake_ops():
    def layout(p,i,n,t,w,h):
        assert p.dtype==i.dtype==torch.int32 and (n,t,w,h)==(1,4,2,2)
        return torch.tensor([0],dtype=torch.int32),torch.ones(1,2,2,dtype=torch.bool),p,p,p
    def intersect(m,r,d,mask,tiles,n,t,w,h,image_ids):
        assert image_ids.dtype==torch.int32 and (n,t,w,h)==(1,4,2,2)
        return torch.tensor([0,2]),torch.tensor([0,1])
    def render(m,conics,c,o,i,t,off,f,bits,cs,pm,w,h,ts,tw,th,packed):
        assert packed and c.shape==(2,3) and (w,h,ts,tw,th)==(7,5,4,2,2)
        weights=torch.tensor([.4,.36]); rgb=(c*weights[:,None]).sum(0).expand(len(i),3)
        return rgb,torch.full((len(i),1),.76)
    return SimpleNamespace(build_sparse_tile_layout=layout,isect_tiles_sparse=intersect,rasterize_to_pixels_sparse=render)


def test_packed_ids_and_gradient():
    def raster(*args):pass
    b=RasterBackend(SimpleNamespace(rasterization=raster,__version__='1.6.0'),fake_ops())
    assert b.capabilities()['sparse_color_api_available'] and not b.capabilities()['sparse_cuda_verified']
    local=b.prepare_sparse_colors(projection(),torch.tensor([[2,3],[0,0]]),3)
    c=torch.tensor([[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]],requires_grad=True)
    rgb,a=local(c)
    torch.testing.assert_close(rgb,torch.tensor([[.36,0.,.4],[.36,0.,.4]]))
    rgb.sum().backward()
    torch.testing.assert_close(c.grad,torch.tensor([[.72]*3,[0.]*3,[.8]*3]))
    assert torch.allclose(a,torch.full((2,1),.76))


@pytest.mark.parametrize('pixels', [[[0,0],[0,0]],[[5,0]],[[0,-1]],[[0,7]]])
def test_invalid_pixels(pixels):
    with pytest.raises(ValueError):SparseColorRaster(fake_ops(),projection(),torch.tensor(pixels),3)


def test_reject_incomplete_metadata_and_unavailable_api():
    m=projection();m.pop('opacities')
    with pytest.raises(ValueError):SparseColorRaster(fake_ops(),m,torch.tensor([[0,0]]),3)
    b=RasterBackend(SimpleNamespace(rasterization=lambda *a:None,__version__='1.5.3'))
    with pytest.raises(RuntimeError):b.prepare_sparse_colors(projection(),torch.tensor([[0,0]]),3)


@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_native_sparse_parity():
    pytest.importorskip('gsplat')
    b=RasterBackend()
    if not b.capabilities()['sparse_color_api_available']:pytest.skip('gsplat sparse API unavailable')
    from gsplat_probe import sparse_probe
    m=torch.tensor([[0.,0.,3.],[.1,.03,3.2]],device='cuda');q=torch.tensor([[1.,0.,0.,0.]]*2,device='cuda');s=torch.full((2,3),.1,device='cuda');o=torch.tensor([.8,.7],device='cuda');c=torch.tensor([[1.,.5,.2],[.1,.8,.3]],device='cuda');v=torch.eye(4,device='cuda')[None];k=torch.tensor([[[100.,0.,32.],[0.,100.,32.],[0.,0.,1.]]],device='cuda')
    assert sparse_probe(b,m,q,s,o,c,v,k)['status']=='passed'
