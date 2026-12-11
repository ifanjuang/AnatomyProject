import numpy as np
import torch
import pytest
from coherent_transport import project,graph,candidate
from test_regional_proposal import plane
from guarded_ray import GuardedRay


def test_signed_graph_fixed_anchor_and_cut():
    a=np.array([0,1,2,4,5]);b=a+1;c=np.full(len(a),.02)
    raw=np.array([.1,.1,-.1,-.1,.1,.1,.1,.1]);allowed=np.ones(8,bool);allowed[0]=False
    out,r=project(raw,allowed,(a,b,c))
    assert out[0]==out[7]==0 and out[4]==pytest.approx(.1)
    assert np.all(np.abs(out[a]-out[b])<=c+1e-12)
    assert np.all(out*raw>=0) and np.all(abs(out)<=abs(raw))


def test_coherent_footprint_rejection_reprojects_neighbours():
    g,z,K,x=plane();p=g.mean_vectors.clone();visible=torch.ones(len(p[0]),dtype=torch.bool)
    edges=graph(g,[1,24,24],48.,(24,24),visible)
    allowed=visible.clone();allowed[12::24]=False
    w=GuardedRay(z.numpy(),(z*1.03).numpy(),48.)
    b,report,codes=candidate(g,w,allowed,edges,.5,lambda s:torch.ones(len(s.mean_vectors[0]),dtype=torch.bool))
    assert report['changed']>0 and report['max_edge_budget_ratio']<=1.00001
    assert torch.equal(b.mean_vectors[0,~allowed],p[0,~allowed]) and torch.equal(g.mean_vectors,p)
    assert torch.equal(b.quaternions,g.quaternions)
    assert (codes==5).sum()==report['changed']
    from relief_guard import evaluate
    r,_=evaluate(g,b,[1,24,24],48.,(24,24),visible,codes)
    assert r['accepted'],r


def test_high_detail_actual_raster_grid():
    from perspective_audit import raster_grid,view_plan
    h,w=1224,816
    hw,k=raster_grid(1800.,(h,w),3_000_000)
    assert 2_990_000<hw[0]*hw[1]<=3_000_000
    assert k[0,0]==pytest.approx(1800*hw[1]/w)
    assert k[0,2]==pytest.approx(hw[1]/2)
    assert view_plan(max_pixels=8_000_000)['max_pixels']==8_000_000


def test_corroboration_extends_eligible_region_but_keeps_global_rejection():
    from regional_proposal import propose
    from geometry_evidence import DepthObservation,NormalObservation
    from test_regional_proposal import grid
    z,K=grid();prior=z*1.2;prior[48:]*=.86
    # external source with same relative geometry, arbitrary global scale
    o=DepthObservation('moge','moge3','fixture','a'*64,K,prior*2,torch.ones_like(z),True)
    normals=torch.zeros((*z.shape,3));normals[...,2]=-1
    n=NormalObservation('moge-normal','moge3','fixture','a'*64,K,normals,torch.ones_like(z),True)
    a,m=propose(z,prior,z.bool(),K,observations=[o],normal=n,image_sha256='a'*64)
    assert a['status']=='numerical_proposal' and not a['agreement']['accepted']
    assert a['external_evidence']['additional_region_pixels']>0
    assert a['external_normal']['admitted']>0 and a['solver']['normal_edges']>0
    assert not a['geometry_publication_allowed']
    assert torch.equal(m['solver_reference'],z*a['scale'])
    assert not m['transport_admission'][:,0].isnan().any()


def test_export_fixed_camera_and_normal(tmp_path):
    from moge3_export import export
    from PIL import Image
    from metric_integrity import digest
    h,w=24,32;f=48.;y,x=np.indices((h,w));z=np.full((h,w),2,np.float32)
    points=np.stack(((x-(w-1)/2)*z/f,(y-(h-1)/2)*z/f,z),-1).astype(np.float32)
    n=np.zeros_like(points);n[...,2]=-1
    p=dict(points=points,depth=z,mask=np.ones((h,w),bool),intrinsics=np.array([[f/w,0,.5],[0,f/h,.5],[0,0,1]]),normal=n)
    im=tmp_path/'image.png';Image.new('RGB',(w,h)).save(im)
    path=tmp_path/'native.npz';export(p,im,path,f,'Ruicheng/moge-3-vitl','test')
    with np.load(path,allow_pickle=False) as data:
        assert data['image_sha256']==digest(im) and data['normal_convention']=='moge3_opencv_xyz'
    with pytest.raises(ValueError,match='fixed-FOV'):export(p,im,tmp_path/'bad.npz',f+1,'Ruicheng/moge-3-vitl','test')


def test_sapiens_anatomical_policy_preserves_reference_detail_and_raw_conflict():
    from geometry_evidence import collect,DepthObservation
    from test_regional_proposal import grid
    z,K=grid();y,x=torch.meshgrid(torch.arange(z.shape[0]),torch.arange(z.shape[1]),indexing='ij')
    # A smooth anatomical residual plus high-frequency disagreement.
    ref=z*(.012*((x%2)*2-1)).exp();h=z*(.018*torch.sin(x/12)).exp()
    def obs(name,family,d):return DepthObservation(name,family,'test','a'*64,K,d,torch.ones_like(z),True)
    sources=[obs('human','sapiens2',h)]
    a=collect(ref,K,'a'*64,sources);b=collect(ref,K,'a'*64,sources,anatomical=True)
    assert b['report']['anatomical_policy']['sapiens_coarse_weight']==2
    assert torch.equal(a['source_bits'],b['source_bits']) and torch.equal(a['weight'],b['weight'])
    # Attenuate high-frequency corrections from the lower-detail human head.
    da=(a['target']/ref).log();db=(b['target']/ref).log()
    assert (db[:,1:]-db[:,:-1]).abs().mean() < .5*(da[:,1:]-da[:,:-1]).abs().mean()
    other=obs('other','moge3',ref*torch.where(x<z.shape[1]//2,1.06,.94))
    a=collect(ref,K,'a'*64,[*sources,other]);b=collect(ref,K,'a'*64,[*sources,other],anatomical=True)
    assert torch.equal(a['conflict'],b['conflict']) and torch.equal(a['edge_x'],b['edge_x'])
