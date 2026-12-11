import json
import math
from pathlib import Path
import numpy as np
import pytest
import torch
from adaptive_confidence import _rotation
from hybrid_transport_torch import _quaternion
from multisource_job import G
from reference_raster import ReferenceRaster
from perspective_audit import camera, raster_grid, render, compare, audit, run, VIEWS, probe_camera_contract, view_plan, orbit_angle, refinement_plan
from metric_integrity import digest


class OrbitReference:
    """Use small CPU raster in camera coordinates (independent rigid transform)."""
    version='test-orbit-reference'
    def __call__(self,p,q,s,o,c,V,K,w,h,**kw):
        R=V[0,:3,:3];t=V[0,:3,3]
        return ReferenceRaster()(p@R.T+t,_quaternion(R[None]@_rotation(q)),s,o,c,
            torch.eye(4,dtype=p.dtype,device=p.device)[None],K,w,h,**kw)


def test_camera_and_resize():
    p=torch.tensor([0.,0.,2.]);V=camera(p,15,-15)
    torch.testing.assert_close(V[:3,:3]@p+V[:3,3],p)
    torch.testing.assert_close(V[:3,:3].T@V[:3,:3],torch.eye(3),atol=1e-6,rtol=0)
    assert torch.linalg.det(V[:3,:3])==pytest.approx(1.)
    assert V[:3,3].norm()>0
    torch.testing.assert_close(camera(p,0,0),torch.eye(4))
    hw,K=raster_grid(1000.,(800,1200))
    assert math.prod(hw)<=250000
    thin,_=raster_grid(100.,(1,10000),100);assert math.prod(thin)<=100
    np.testing.assert_allclose([K[0,2],K[1,2]],[hw[1]/2,hw[0]/2])
    np.testing.assert_allclose([K[0,0],K[1,1]],[1000*hw[1]/1200,1000*hw[0]/800])


def scene(device='cpu'):
    p=torch.tensor([[[0.,0.,2.],[0.,0.,4.]]],device=device)
    q=torch.tensor([[[1.,0.,0.,0.]]*2],device=device)
    s=torch.full_like(p,.1);o=torch.tensor([[.99,.9]],device=device)
    return G(p,s,q,torch.full_like(p,.25),o)


def test_reference_orbit_probe():
    assert probe_camera_contract(OrbitReference(),'cpu')['status']=='passed'


@pytest.mark.skipif(not torch.cuda.is_available(),reason='requires native gsplat CUDA')
def test_cuda_orbit_probe():
    from raster_backend import RasterBackend
    assert probe_camera_contract(RasterBackend(),'cuda')['status']=='passed'


def uniform_maps():
    a=torch.ones(9,9);z=a*2
    return dict(alpha=a,depth=z,coherent=a.bool(),source_observed_share=a.clone(),rgb=torch.ones(9,9,3)*.25,log_std=a*0)


def test_interior_loss_vs_unknown_and_boundary():
    a=uniform_maps();b=uniform_maps();b['alpha'][4,4]=.1;b['alpha'][0,0]=.1
    b['source_observed_share'][3,3]=.1
    r,m=compare(a,b)
    assert r['lost_high_alpha_pixels']==2 and r['interior_loss_suspect_pixels']==1
    assert r['largest_interior_loss_component']==1 and r['new_low_source_mass_pixels']==1
    assert m['interior_loss_suspect'][4,4] and not m['interior_loss_suspect'][0,0]
    a['depth'][:,5:]=4 # natural nose/cheek boundary
    r,m=compare(a,b)
    assert r['interior_loss_suspect_pixels']==0
    a['source_observed_share'][:]=.2
    r,m=compare(a,b)
    assert r['status']=='insufficient_reference_interior' and not m['interior_loss_suspect'].any()


def test_full_paired_raster_and_immutability(tmp_path):
    g=scene();p=g.mean_vectors.clone();seen=torch.tensor([True,False])
    r=audit(g,g,seen,30.,(15,15),OrbitReference(),tmp_path,preset='fast')
    assert set(r['views'])=={x[0] for x in VIEWS}
    for name,v in r['views'].items():
        assert v['interior_loss_suspect_pixels']==v['lost_high_alpha_pixels']==v['gained_high_alpha_pixels']==0
        assert all(digest(tmp_path/name/k)==s for k,s in v['artifacts'].items())
    assert torch.equal(p,g.mean_vectors)


def test_sealed_input_and_skip(tmp_path):
    from native_reference import publish
    from native_transport import state
    from enhanced_ply import write
    job=tmp_path/'job';(job/'cache').mkdir(parents=True)
    (job/'cache/000000.png').write_bytes(b'image fixture');(job/'cache/000000.npz').write_bytes(b'depth fixture')
    g=scene();s=state(g)
    def writer(x,f,hw,path):write(path,x,f,hw[1],hw[0])
    nr=publish(job,'000000',s,30.,(15,15),dict(grid_lhw=[2,1,1],native_global_scale=1.),writer)
    root=tmp_path/'transport';(root/'native_transport').mkdir(parents=True)
    path=root/'native_transport/000000.ply';write(path,s,30.,15,15)
    rows=root/'row_visibility.npz';np.savez(rows,total_mass=np.array([1.,0.],np.float32))
    r=dict(schema='sharp2.native_spatial/2',status='diagnostic_complete',job=str(job),frame='000000',geometry_published=True,input_sha256={'native':nr['ply_sha256']},native_transport=dict(status='accepted_single_view_candidate',reason='accepted',path='native_transport/000000.ply',sha256=digest(path),row_visibility_sha256=digest(rows),scale=1.))
    report=root/'report.json';report.write_text(json.dumps(r))
    out=tmp_path/'audit';result=run(root,out,device='cpu',backend=OrbitReference())
    assert result['status']=='diagnostic_complete' and not result['independent_view_validated']
    assert len(result['views'])==17 and result['adaptive_views']==[]
    assert result['sampling']['max_angle_degrees']==45
    assert result['observed_rows']==1 and digest(path)==r['native_transport']['sha256']
    with pytest.raises(ValueError,match='outside'):run(root,root/'inside',device='cpu',backend=OrbitReference())
    rows.write_bytes(b'changed')
    with pytest.raises(ValueError,match='integrity'):run(root,tmp_path/'tampered',device='cpu',backend=OrbitReference())
    assert json.loads((tmp_path/'tampered/report.json').read_text())['status']=='failed'
    r['geometry_published']=False;r['native_transport']=dict(status='rollback',reason='transaction_rejected');report.write_text(json.dumps(r))
    assert run(root,tmp_path/'skipped',device='cpu',backend=OrbitReference())['status']=='skipped_no_candidate'


def test_source_invariant_radial_tear_revealed_by_orbit(tmp_path):
    h=w=24;f=50.;z=2.
    y,x=torch.meshgrid(torch.arange(h),torch.arange(w),indexing='ij')
    p=torch.stack(((x-(w-1)/2)*z/f,(y-(h-1)/2)*z/f,torch.full_like(x,z,dtype=torch.float32)),-1).reshape(1,-1,3)
    q=torch.zeros((1,h*w,4));q[...,0]=1;s=torch.full_like(p,.027);o=torch.full((1,h*w),.99)
    g=G(p,s,q,torch.full_like(p,.25),o);seen=torch.ones(h*w,dtype=torch.bool)
    ratio=torch.where(x.flatten()>=w/2,1.30,1.).reshape(1,-1,1)
    b=g._replace(mean_vectors=p*ratio,singular_values=s*ratio)
    K=torch.tensor(raster_grid(f,(h,w))[1],dtype=torch.float32);pivot=torch.tensor([0.,0.,z]);r=OrbitReference()
    results=[]
    for angle in (0,-15,15,-30,30,-45,45):
        V=camera(pivot,angle,0);a=render(g,seen,V,K,(h,w),r);c=render(b,seen,V,K,(h,w),r)
        stats,_=compare(a,c);results.append(stats)
    assert results[0]['interior_loss_suspect_pixels']==0
    assert results[0]['interior_linear_rgb_change']['p99']<1e-6
    assert all(v['interior_loss_suspect_pixels']>0 for v in results[1:3])
    assert all(v['reference_interior_pixels']>0 and v['interior_loss_suspect_pixels']>0 for v in results[3:])
    report=audit(g,b,seen,f,(h,w),r,tmp_path,preset='vr',extra_views=2)
    assert report['executed_views']==19 and len(report['adaptive_views'])==2
    for item in report['adaptive_views']:
        v=report['views'][item['view']]
        assert v['orbit_degrees']==pytest.approx(sum(item['interval_degrees'])/2)
        assert (tmp_path/item['view']/'maps.npz').is_file()


@pytest.mark.parametrize('preset,count,limit',[('fast',5,15),('enhanced',9,30),('vr',17,45)])
def test_view_plan(preset,count,limit):
    plan=view_plan(preset);views=plan['views']
    assert len(views)==len({v[0] for v in views})==count
    assert max(orbit_angle(y,p) for _,y,p in views)==pytest.approx(limit)
    assert all(orbit_angle(y,p)<=limit+1e-8 for _,y,p in views)
    pivot=torch.tensor([0.,0.,2.])
    for _,y,p in views:
        V=camera(pivot,y,p);C=-V[:3,:3].T@V[:3,3]
        torch.testing.assert_close((C-pivot).norm(),pivot.norm())
        torch.testing.assert_close(V[:3,:3]@pivot+V[:3,3],pivot)
        actual=math.degrees(math.acos(max(-1,min(1,float(torch.dot(C-pivot,-pivot)/(pivot.norm()**2))))))
        assert actual==pytest.approx(orbit_angle(y,p),abs=.01)


def test_custom_and_adaptive_budget():
    assert view_plan('custom',22.5)['axis_angles']==[15,22.5]
    for args in [('custom',None),('vr',45),('custom',float('nan')),('custom',46),('vr',None,9),('vr',None,0,8000001)]:
        with pytest.raises(ValueError):view_plan(*args)
    plan=view_plan('vr',extra_views=2)
    base=dict(reference_interior_pixels=100,largest_interior_loss_component=0,interior_loss_fraction=0.)
    alert=dict(reference_interior_pixels=100,largest_interior_loss_component=5,interior_loss_fraction=.05)
    results={name:dict(base) for name,_,_ in plan['views']}
    assert refinement_plan(plan,results)==[]
    results['yaw_left_30']=alert;results['yaw_left_45']=alert
    results['yaw_right']=dict(alert,reference_interior_pixels=0,interior_loss_fraction=None)
    extra=refinement_plan(plan,results)
    assert len(extra)==2
    assert extra[0][0]==('yaw_left_refine_22p5',-22.5,0.)
    assert extra[1][0]==('yaw_left_refine_37p5',-37.5,0.)
    assert all(r['reason']=='alert_transition' or r['reason']=='interior_loss_alert' for _,r in extra)


def test_wide_framing_same_camera(tmp_path):
    g=scene();seen=torch.ones(2,dtype=torch.bool)
    r=audit(g,g,seen,30.,(15,15),OrbitReference(),tmp_path,preset='vr',extra_views=0)
    assert len(r['views'])==17
    for v in r['views'].values():
        assert v['reference_framing']==v['candidate_framing']
        assert v['interior_loss_suspect_pixels']==0
    assert r['views']['yaw_left_45']['reference_framing']['in_frame_center_fraction']<1
