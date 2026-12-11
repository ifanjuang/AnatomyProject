import json
import numpy as np
import pytest
import torch
from split_detail import residual_tensors,appearance_plan,corroborate
from test_topology_moments import state

@pytest.mark.parametrize('axis',[0,1])
def test_appearance_direction_is_tangential(axis):
    s=state(1);K=np.array([[300.,0,47.5],[0,300,47.5],[0,0,1.]])
    a=.5+.3*torch.sin(torch.arange(96)*.6)
    t=(a[:,None] if axis==0 else a[None,:]).expand(96,96)[...,None].expand(96,96,3)
    r=torch.full_like(t,.5);mask=torch.ones((96,96),dtype=torch.bool)
    d,f=appearance_plan(s,[0],np.array([[0,0,-1.]]),K,residual_tensors(t,r,mask))[0]
    np.testing.assert_allclose(np.abs(d),[axis,1-axis,0],atol=1e-8);assert f==.5
    assert appearance_plan(s,[0],np.array([[0,0,-1.]]),K,residual_tensors(t,t,mask))==[None]
    mask[47:50,47:50]=False
    assert appearance_plan(s,[0],np.array([[0,0,-1.]]),K,residual_tensors(t,r,mask))==[None]

def test_normal_corroboration_separates_disagreement_and_sign():
    n=torch.tensor([[0.,0.,-1.]]).expand(4,3);e=torch.tensor([[.1,0.,-.994987],[0.,0.,1.],[1.,0.,0.],[float('nan'),0.,0.]])
    valid=torch.ones(4,dtype=torch.bool);obs=dict(normals=n,valid=valid,normal_valid=valid)
    ext=dict(normals=e,valid=valid,normal_valid=valid)
    blended,good=corroborate(obs,ext)
    assert good.tolist()==[True,True,False,False];assert .02<blended[0,0]<.03
    torch.testing.assert_close(blended[1:],n[1:]);torch.testing.assert_close(blended.norm(dim=1),torch.ones(4))

@pytest.mark.skipif(not torch.cuda.is_available(),reason='CUDA unavailable')
def test_frequency_cuda_parity():
    s=state(1);K=np.array([[300.,0,47.5],[0,300,47.5],[0,0,1.]])
    t=(.5+.3*torch.sin(torch.arange(96)*.6))[:,None,None].expand(96,96,3);r=torch.full_like(t,.5);m=torch.ones((96,96),dtype=torch.bool)
    out=[]
    for device in ('cpu','cuda'):
        out.append(appearance_plan(s,[0],np.array([[0,0,-1.]]),K,residual_tensors(t.to(device),r.to(device),m.to(device)))[0])
    np.testing.assert_allclose(out[0][0],out[1][0]);assert out[0][1]==out[1][1]

@pytest.mark.parametrize('contradiction,hidden',[(False,False),(True,False),(False,True)])
def test_worker_multisource_and_persistent_observations(tmp_path,contradiction,hidden):
    from PIL import Image
    from direct_gs import save
    from pipeline import Cache
    from refine_topology import run
    from metric_integrity import digest
    from ply_audit import read_vertices,columns
    job=tmp_path/'job';(job/'cache').mkdir(parents=True);(job/'PLY').mkdir()
    s=state(4 if hidden else 3)
    if hidden:s['means'][-1,2]=3.
    p=job/'PLY/000000.ply';save(p,s['means'],np.full((len(s['ids']),3),100,np.uint8),s['scales'],s['quats']);original=p.read_bytes()
    size=96;f=300.;a=np.round(128+50*np.sin(np.arange(size)*.6)).astype(np.uint8)
    image=np.broadcast_to(a[:,None,None],(size,size,3)).copy();im=job/'cache/000000.png';Image.fromarray(image).save(im)
    np.savez(job/'cache/000000.npz',depth=np.full((size,size),2,np.float32));Cache(job).commit('cache',['000000.png','000000.npz'])
    (job/'animation.json').write_text(json.dumps(dict(sampling='adaptive',kind='image',metric_scale=1,frames=[dict(name='000000',width=size,height=size,focal_px=f)])))
    nm=tmp_path/'normal.npz';n=np.broadcast_to(np.array([1.,0.,0.] if contradiction else [.1,0.,-np.sqrt(.99)],np.float32),(size,size,3)).copy()
    np.savez(nm,normals=n,normal_convention='camera_xyz_aligned',image_sha256=digest(im))
    s0=s
    class Mock:
        version='synthetic-detail'
        def __call__(self,p,q,s,o,c,view,K,w,h,**opts):
            rgb=(c.mean(0)*.9).expand(1,h,w,3)
            if opts.get('render_mode')=='RGB+ED':
                if len(p)==len(s0['ids'])+1:rgb=rgb+.1
                rgb=torch.cat((rgb,torch.full((1,h,w,1),2.)),dim=-1)
            return rgb,torch.full((1,h,w,1),.9),{}
    result=run(job,backend=Mock(),device='cpu',max_edits=1,split_placement='multisource',normal_map=nm)
    assert result['status']=='accepted';assert result['appearance_direction_proposals']==1
    assert result['external_normal_corroborated_children']==(0 if contradiction else 2);assert p.read_bytes()==original
    v,_=read_vertices(result['output']);centers=columns(v,('x','y','z'))[-2:];assert abs(centers[0,1]-centers[1,1])>.01;assert abs(centers[0,2]-centers[1,2])<1e-7
    with np.load(result['surface_normal_artifact'],allow_pickle=False) as data:
        assert data['ply_sha256'].item()==digest(result['output']);assert len(data['ids'])==len(s['ids'])+1
        valid=data['surface_observation_valid'];assert valid.sum()==4
        assert data['external_corroborated'].sum()==(0 if contradiction else 4)
        np.testing.assert_allclose(data['normal_external_camera'][valid],np.tile(n[0,0],(4,1)),atol=1e-6)
        assert np.isnan(data['normal_external_camera'][~valid]).all()
        np.testing.assert_allclose(np.linalg.norm(data['normal_geometry_local'][valid],axis=1),1.,atol=1e-6)

        from adaptive_confidence import _rotation
        R=_rotation(torch.from_numpy(columns(v,('rot_0','rot_1','rot_2','rot_3')).copy())).numpy()
        np.testing.assert_allclose((R[valid]@data['normal_external_local'][valid,:,None])[...,0],data['normal_external_camera'][valid],atol=1e-6)
