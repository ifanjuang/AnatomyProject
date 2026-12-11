import pytest
import torch
from native_visibility import masses,relative_sigma,thickness,probe
from native_spatial import moments
from native_transport import post_gate
from multisource_job import G
from reference_raster import ReferenceRaster
from enhanced_transaction import apply
import numpy as np


def scene(device='cpu'):
    p=torch.tensor([[[0.,0.,2.],[0.,0.,4.]]],device=device)
    q=torch.tensor([[[1.,0.,0.,0.]]*2],device=device)
    return G(p,torch.full_like(p,.02),q,torch.zeros_like(p),torch.tensor([[.999,.001]],device=device))


def test_row_mass_and_hidden_protection():
    g=scene();mask=torch.ones((9,9),dtype=torch.bool)
    r=masses(g,mask,20.,mask.shape,ReferenceRaster())
    assert r['allowed'].tolist()==[True,False]
    assert r['admitted_share'][0]==1
    assert r['total_mass'][0]>r['total_mass'][1]
    assert probe(ReferenceRaster(),'cpu')['status']=='passed'
    mask[:]=False
    assert not masses(g,mask,20.,mask.shape,ReferenceRaster())['allowed'].any()


def test_thickness_rotation_and_scale_invariance():
    g=scene();s=g.singular_values.clone();s[0,0]=torch.tensor([.4,.02,.02]);g=g._replace(singular_values=s)
    assert relative_sigma(g)[0]==pytest.approx(.01)
    q=g.quaternions.clone();q[0,0]=torch.tensor([2**-.5,0,2**-.5,0]);g=g._replace(quaternions=q)
    assert relative_sigma(g)[0]==pytest.approx(.2)
    torch.testing.assert_close(relative_sigma(g),relative_sigma(g._replace(mean_vectors=g.mean_vectors*1.2,singular_values=g.singular_values*1.2)))
    r=ReferenceRaster();m=moments(g.mean_vectors[0],q[0],s[0],g.opacities[0],[2,1,1],20.,(9,9),r)
    t=thickness(g,m,20.,(9,9),r)
    assert m['support'][4,4] and not t['support'][4,4]


def test_log_gate_detects_support_loss_and_dp2_regression():
    z=torch.full((8,8),2.);mask=torch.ones_like(z,dtype=torch.bool);a=torch.ones_like(z)
    before=dict(depth=z,support=mask,alpha=a);maps=dict(transport_admission=a,fixed_support=mask,prior=z*1.1,solver_target=z*1.05)
    assert post_gate(before,dict(depth=z*1.025,support=mask,alpha=a),maps)['accepted']
    lost=mask.clone();lost[0,0]=False
    assert 'lost_fixed_support' in post_gate(before,dict(depth=z*1.025,support=lost,alpha=a),maps)['reasons']
    maps['prior']=z*.99
    assert 'dp2_regression' in post_gate(before,dict(depth=z*1.025,support=mask,alpha=a),maps)['reasons']


def test_external_admission_cannot_move_hidden_row():
    from test_enhanced_transaction import sample
    g=sample();r=np.full((64,64),2,np.float32);rgb=np.full((64,64,3),137,np.uint8)
    def render(p,q,s,o,c,V,K,w,h,**kw):
        rr=torch.ones((1,h,w,4));rr[...,:3]=.25;rr[...,3]=p[0,2]
        return rr,torch.ones((1,h,w,1)),{}
    result,report=apply(g,r,r*1.05,np.ones_like(r),rgb,64.,backend=render,transport_mode='hybrid-torch',allowed_rows=torch.tensor([True,False,False]))
    assert report['status']=='accepted';assert torch.equal(result.mean_vectors[:,1:],g.mean_vectors[:,1:]);assert report['changed']==1
    with pytest.raises(ValueError,match='row admission'):apply(g,r,r*1.05,np.ones_like(r),rgb,64.,backend=render,allowed_rows=torch.ones(3))


@pytest.mark.skipif(not torch.cuda.is_available(),reason='requires native gsplat CUDA')
def test_native_cuda_row_probe():
    from raster_backend import RasterBackend
    assert probe(RasterBackend(),'cuda')['status']=='passed'


def test_reference_raster_complete_transport(tmp_path):
    from native_transport import execute
    from native_spatial import compare
    from camera_contract import intrinsics
    from metric_integrity import digest
    from PIL import Image
    h=w=24;f=48.;r=ReferenceRaster()
    y,x=torch.meshgrid(torch.arange(h),torch.arange(w),indexing='ij');z=torch.full((h,w),2.)
    p=torch.stack(((x-(w-1)/2)*z/f,(y-(h-1)/2)*z/f,z),-1).reshape(1,-1,3)
    q=torch.zeros((1,h*w,4));q[...,0]=1;s=torch.full_like(p,.035);o=torch.full((1,h*w),.99)
    g=G(p,s,q,torch.full_like(p,.25),o);grid=[1,h,w]
    m=thickness(g,moments(p[0],q[0],s[0],o[0],grid,f,(h,w),r),f,(h,w),r)
    prior=z*1.1*(1+.02*torch.sin(x/5.))
    report,maps=compare(m,m,prior,torch.tensor(intrinsics(f,(h,w)),dtype=torch.float32),'a'*64,solve=True)
    im=tmp_path/'image.png';Image.new('RGB',(w,h),(137,137,137)).save(im)
    execute(g,None,grid,f,(h,w),r,maps,report,{'image':im},{'image':digest(im)},tmp_path,'000000',publish=False)
    result=report['native_transport']
    assert result['status']=='test_candidate_only' and result['transaction']['changed']>0
    assert result['log_moment_gate']['accepted'] and not report.get('geometry_published',False)
    assert not list(tmp_path.rglob('*.ply')) and result['row_visibility_sha256']==digest(tmp_path/'row_visibility.npz')
    assert result['jacobian_audit']['changed_rows']>0
    assert result['deformation_artifact']['sha256']==digest(tmp_path/'deformation_audit.npz')
    with np.load(tmp_path/'deformation_audit.npz',allow_pickle=False) as audit:
        assert audit['edge_class'].shape==(h*w,2)
        assert audit['changed'].sum()==result['jacobian_audit']['changed_rows']
        assert np.isfinite(audit['determinant'][audit['changed']]).all()
    assert torch.equal(g.mean_vectors,p)


def test_rejected_scale_does_not_render(tmp_path):
    from native_transport import execute
    r=dict(scale_candidate_admitted=False,solver=dict(guidance_applied=False))
    execute(None,None,None,None,None,None,{},r,{}, {},tmp_path,'000000')
    assert r['native_transport']['status']=='rollback' and not list(tmp_path.iterdir())


def test_protected_single_pixel_and_background_alpha():
    z=torch.full((20,20),2.);support=torch.ones_like(z,dtype=torch.bool);support[-1,-1]=False
    a=support.float();active=torch.zeros_like(z);active[:10]=1
    before=dict(depth=z,support=support,alpha=a)
    maps=dict(transport_admission=active,fixed_support=support,prior=z*1.1,solver_target=z*1.05)
    after=z.clone();after[:10]*=1.025;after[10,0]=2.5
    r=post_gate(before,dict(depth=after,support=support,alpha=a),maps)
    assert 'protected_log_depth_changed' in r['reasons']
    after[10,0]=2.;alpha=a.clone();alpha[-1,-1]=.5
    assert 'protected_alpha_changed' in post_gate(before,dict(depth=after,support=support,alpha=alpha),maps)['reasons']


def test_candidate_gate_retries_lower_strength():
    from enhanced_transaction import select
    def evaluate(x):return dict(mse=.01,mae=.1,gradient_mae=.1,depth_fixed_log_error=.1-x*.01,protected_depth_error=0.,alpha_mean=.95,opaque_fraction=.8)
    def gate(x):return dict(accepted=x<=.25,reasons=[] if x<=.25 else ['protected'])
    x,r=select(0.,lambda s:s,evaluate,'test',candidate_gate=gate)
    assert x==.25 and r['attempts'][0]['reasons']==['candidate:protected']
    assert r['attempts'][1]['candidate_gate']['accepted']
