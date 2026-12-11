import numpy as np
from scipy.spatial.transform import Rotation
from native_normal_refinement import refine


def fixture(noise=.06, size=48):
    y,x=np.indices((size,size))
    z=2.+.001*x+.0007*y+noise*.01*((x+y)%2)
    p=np.stack((.01*x,.01*y,z),-1).astype(np.float32).reshape(-1,3)
    # Deliberately biased starting tangent, with exact corresponding quaternion.
    q=Rotation.from_euler('y',12,degrees=True)
    return dict(means=p,normal=np.tile(q.as_matrix()[:,2],(len(p),1)).astype(np.float32),
                quats=np.tile(q.as_quat()[[3,0,1,2]],(len(p),1)).astype(np.float32),
                scales=np.tile([.006,.004,.0005],(len(p),1)).astype(np.float32),
                uv=np.stack((x,y),-1).reshape(-1,2).astype(np.int32),
                opacities=np.full(len(p),.95,np.float32),srgb=np.full_like(p,.5))


def test_normal_only_and_analytic_plane():
    d=fixture();r,chosen,report=refine(d,(48,48),batch=256)
    truth=np.array([-.1,-.07,1.]);truth/=np.linalg.norm(truth)
    old=np.median(np.abs(d['normal']@truth))
    assert report['changed_rows']>1000
    assert np.median(np.abs(r['normal']@truth))>old+.01
    for key in ('means','scales','uv','opacities','srgb'):
        np.testing.assert_array_equal(r[key],d[key])
    R=Rotation.from_quat(r['quats'][:,[1,2,3,0]]).as_matrix()
    np.testing.assert_allclose(np.abs((R[:,:,2]*r['normal']).sum(1)),1,atol=1e-5)
    np.testing.assert_array_equal(r['quats'][chosen==0],d['quats'][chosen==0])


def test_hole_and_depth_step_protection():
    d=fixture();x,y=d['uv'].T;d['means'][x>=24,2]+=1
    keep=~((x==10)&(y==10));d={k:v[keep] for k,v in d.items()}
    _,chosen,_=refine(d,(48,48),batch=128)
    x,y=d['uv'].T
    assert np.all(chosen[(x==23)|(x==24)]==0)
    assert np.all(chosen[(abs(x-10)<=1)&(abs(y-10)<=1)]==0)
    for r in (1,2,4,8):
        mask=chosen==r
        assert np.all(np.maximum(abs(x[mask]-10),abs(y[mask]-10))>r)
        assert np.all(np.minimum(abs(x[mask]-23),abs(x[mask]-24))>r)


def test_scale_and_batch_invariance():
    d=fixture();a,ra,_=refine(d,(48,48),batch=31)
    other=dict(d,means=d['means']*4,scales=d['scales']*4)
    b,rb,_=refine(other,(48,48),batch=512)
    np.testing.assert_array_equal(ra,rb)
    np.testing.assert_allclose(a['normal'],b['normal'],atol=1e-6)


def test_exact_normal_no_forced_change():
    d=fixture(noise=0);n=np.array([-.1,-.07,1.]);n/=np.linalg.norm(n)
    rot=Rotation.align_vectors(n[None],np.array([[0,0,1.]]))[0]
    d['normal'][:]=n;d['quats'][:]=rot.as_quat()[[3,0,1,2]]
    r,chosen,_=refine(d,(48,48))
    assert not chosen.any()
    np.testing.assert_array_equal(r['quats'],d['quats'])
