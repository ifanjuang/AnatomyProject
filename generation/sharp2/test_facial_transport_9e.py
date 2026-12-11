import numpy as np
import pytest
from facial_replay import replay
from facial_registration import register
from canonical_transport import transport,inherit_children
from rdf_native_export import instrument

K=np.array([[100.,0,50],[0,100,50],[0,0,1]])
V=np.array([[0.,0,2],[0,1,2],[1,0,2]])
F=np.array([[0,1,2]])

def test_replay():
    T=np.eye(4);T[:3,3]=[.1,.2,1.]
    p=V+T[:3,3];uv=(p@K.T)[:,:2]/p[:,2:]
    got,r=replay(V,F,K,T,uv,np.ones(3,bool));np.testing.assert_allclose(got,p);assert r['projection_max_px']==0
    assert not r['metric_validated']

@pytest.mark.parametrize('bad',['uv','reflection','depth','mask'])
def test_replay_reject(bad):
    T=np.eye(4);uv=(V@K.T)[:,:2]/V[:,2:];vis=np.ones(3,bool)
    if bad=='uv':uv+=.6
    if bad=='reflection':T[0,0]=-1
    if bad=='depth':T[2,3]=-3
    if bad=='mask':vis[:]=False
    with pytest.raises(ValueError):replay(V,F,K,T,uv,vis)

def reg(points,vertices=V,faces=F,pa=None,fr=None,fa=None):
    N=len(points);M=len(faces)
    return register(points,np.ones(N,int),np.ones(N,bool) if pa is None else pa,vertices,faces,np.ones(M,int) if fr is None else fr,np.ones(M,bool) if fa is None else fa,K)

def test_registration_exact_and_background():
    r=reg([[.2,.3,2],[.2,.3,2]],pa=np.array([True,False]));assert r['accepted'].tolist()==[True,False]
    np.testing.assert_allclose(r['barycentric'][0],[.5,.3,.2]);assert r['face'][1]==-1

@pytest.mark.parametrize('p',[[0,0,2],[.2,.3,2.2],[1,1,2],[np.nan,0,2]])
def test_registration_reject(p):assert not reg([p])['accepted'][0]

def test_occluder_not_admitted():
    v=np.concatenate([V,V*.99]);f=np.array([[0,1,2],[3,4,5]])
    assert not reg([[.2,.3,2]],v,f,fa=np.array([True,False]))['accepted'][0]

def test_region_and_overlap():
    assert not reg([[.2,.3,2]],fr=np.array([2]))['accepted'][0]
    assert not reg([[.2,.3,2]],np.concatenate([V,V]),np.array([[0,1,2],[3,4,5]]))['accepted'][0]

def trans(P,**kw):
    b=np.array([[.5,.3,.2],[.5,.3,.2]]);m=b@V+np.array([0,0,.03]);c=np.broadcast_to(np.diag([.01,.02,.003]),(2,3,3)).copy();n=np.array([[.2,.3,-1.],[0,0,-1.]])
    return transport(V[None],P[None],np.array([0,-1]),b,m,c,n,np.array([True,False]),**kw),m,c,n

def test_anisotropic_shear():
    A=np.array([[1.5,.4,0],[0,.8,0],[0,0,1.]])
    t=np.array([1.,2.,3.]);P=V@A.T+t
    r,m,c,n=trans(P);assert r['accepted'].tolist()==[True,False]
    np.testing.assert_allclose(r['gradient'][0],A,atol=1e-12);np.testing.assert_allclose(r['means'][0],A@m[0]+t)
    np.testing.assert_allclose(r['covariance'][0],A@c[0]@A.T);nn=np.linalg.solve(A.T,n[0]);np.testing.assert_allclose(r['normals'][0],nn/np.linalg.norm(nn))
    for k,a in [('means',m),('covariance',c),('normals',n)]:np.testing.assert_array_equal(r[k][1],a[1])

def test_rotation_and_thickness():
    A=np.array([[0,0,1],[1,0,0],[0,1,0.]])
    r,*_=trans(V@A.T);np.testing.assert_allclose(r['gradient'][0],A,atol=1e-12)
    r,*_=trans(V*2,thickness='area_sqrt');np.testing.assert_allclose(r['gradient'][0],2*np.eye(3))

@pytest.mark.parametrize('P',[V*10,np.repeat(V[:1],3,0)])
def test_transport_reject(P):
    r,m,c,n=trans(P);assert not r['accepted'].any();np.testing.assert_array_equal(r['means'],m)

def test_inheritance():
    r=inherit_children([0,0,0],[1,1,1],[0,1,0],[1,1,2],np.ones(3,bool));assert r.tolist()==[True,False,False]

def test_hook_exact():
    assert '_sharp2_export' in instrument('def x():\n    # 4-panel viz\n    pass\n')
    with pytest.raises(ValueError):instrument('pass')


def test_binding_pipeline(tmp_path):
    from qualify_canonical_binding import run
    import json
    p=np.array([[.2,.3,2],[.2,.3,2],[.4,.4,2.2]])
    uv=np.array([[[0.,0],[0,1],[1,0]]]);cov=np.tile(np.eye(3)[None]*.01,(3,1,1)); n=np.tile([0,0,-1.],(3,1))
    src=tmp_path/'input.npz';dst=tmp_path/'output.npz'
    np.savez(src,sample_points=p,means=p,covariance=cov,normals=n,point_region=np.array([1,0,1]),point_allowed=np.array([True,False,True]),vertices_camera=V,faces_camera=F,face_region=np.array([1]),face_allowed=np.array([True]),K=K,canonical_vertices=V+np.array([3,1,-1]),canonical_faces=F[:,[1,2,0]],canonical_corner_uv=uv[:,[1,2,0]])
    r=run(src,dst);assert r['requested']==2 and r['transported']==1 and r['unadmitted']==1
    with np.load(dst,allow_pickle=False) as d:
        np.testing.assert_allclose(d['uv1'][0],[.2,.3]);np.testing.assert_allclose(d['canonical_means'][0],p[0]+[3,1,-1]);np.testing.assert_array_equal(d['canonical_means'][1:],p[1:]);assert np.isnan(d['uv1'][1:]).all()
    with pytest.raises(ValueError):run(src,dst)


def test_region_comparison_preserves_disagreement():
    from facial_geometry_compare import compare
    z=np.ones((2,2))*2;q=z.copy();q[0,0]=2.2;q[1,1]=np.nan
    n=np.tile([0.,0,-1],(2,2,1));p=n.copy();p[0,0]*=-1
    r=compare(z,q,np.array([[1,2],[2,2]]),np.ones((2,2),bool),reference_normals=n,candidate_normals=p)
    assert r['regions']['1']['median_abs_relative_depth']==pytest.approx(.1)
    assert r['regions']['1']['median_normal_angle_deg']==pytest.approx(180)
    assert r['regions']['2']['supported_iou']==pytest.approx(2/3)
