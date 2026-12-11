import numpy as np
import pytest
from multiface_support import PatchOracle,audit,_segment_distance2
from qualify_canonical_binding import qualify

V=np.array([[0,0,2.],[0,1,2],[1,0,2],[1,1,2]])
F=np.array([[0,1,2],[2,1,3]])
UV=V[F][:,:,:2]
M=np.array([.48,.48,2.]); C=np.eye(3)*.035**2
K=np.array([[100.,0,50],[0,100,50],[0,0,1.]])

def oracle(v=V,p=None,f=F,uv=UV,reg=None,allow=None,**kw):
    return PatchOracle(v,v if p is None else p,f,uv,np.ones(len(f),int) if reg is None else reg,np.ones(len(f),bool) if allow is None else allow,**kw)

def test_ordinary_edge_and_exact_affine():
    A=np.array([[1.4,.2,0],[.1,.8,0],[0,0,1.]])
    r=oracle(p=V@A.T+np.array([3,-2,1])).check(0,M,C)
    assert r[:2]==(0,2);assert max(r[2:])<1e-12

@pytest.mark.parametrize('sigma',[1.,2.,3.5])
def test_inside(sigma):
    assert oracle().check(0,np.array([.2,.2,2]),np.eye(3)*.01**2,sigma)[:2]==(0,1)

def test_winding():
    f=F.copy();f[1]=f[1,::-1];assert oracle(f=f,uv=V[f][:,:,:2]).check(0,M,C)[0]==3

def test_open_boundary():
    assert oracle().check(0,[.01,.3,2],C)[0]==2

@pytest.mark.parametrize('which',['region','allow'])
def test_semantic(which):
    kw={'reg':np.array([1,2])} if which=='region' else {'allow':np.array([True,False])}
    assert oracle(**kw).check(0,M,C)[0]==4

def test_seam():
    uv=UV.copy();uv[1,:,0]+=1
    assert oracle(uv=uv).check(0,M,C)[0]==5

def test_uv_chart_gradient():
    uv=UV.copy();uv[1,2,0]+=.01
    assert oracle(uv=uv).check(0,M,C)[0]==9

def test_warp_jump():
    p=V.copy();p[3,0]+=.1
    assert oracle(p=p).check(0,M,C)[0]==8

def test_curved_source():
    v=V.copy();v[3,2]+=.01
    assert oracle(v=v).check(0,M,C)[0]==6

def test_degenerate_target():
    p=V.copy();p[3]=p[2]
    assert oracle(p=p).check(0,M,C)[0]==7

def test_nonmanifold():
    v=np.vstack((V,[1.1,1.1,2.]));f=np.vstack((F,[2,1,4]))
    assert oracle(v=v,f=f,uv=v[f][:,:,:2]).check(0,M,C)[0]==3

def test_patch_budget():assert oracle(max_faces=1).check(0,M,C)[0]==10

def test_footprint_invalid():assert oracle().check(0,M,np.diag([1e-24,1.,1.]))[0]==11

def test_outside_center():assert oracle().check(0,[.7,.7,2],C)[0]==12

def test_segment_exact_tangent():assert _segment_distance2(np.array([-2.,1.]),np.array([2.,1.]))==1.

def test_anisotropic_reach_not_bounding_circle():
    # Wide along the edge; narrow normal to it. Does not cross the diagonal.
    Q=np.array([[1,1,0],[1,-1,0],[0,0,2.]])/np.sqrt(2);Q[:,2]/=np.sqrt(2)
    cov=Q@np.diag([.001**2,.12**2,.001**2])@Q.T
    assert oracle().check(0,M,cov,sigma=2.)[:2]==(0,1)

def test_disconnected_surface_not_admitted_as_neighbor():
    v=np.vstack((V[:3],V[1:]+[0,0,.001]));f=np.array([[0,1,2],[3,4,5]])
    assert oracle(v=v,f=f,uv=v[f][:,:,:2]).check(0,M,C)[0]==2

def test_large_connected_patch():
    v=np.array([[x,y,2.] for y in range(6) for x in range(6)]);f=[]
    for y in range(5):
        for x in range(5):
            a=y*6+x;f.extend([[a,a+6,a+1],[a+1,a+6,a+7]])
    f=np.array(f);j=2*(2*5+2)
    r=oracle(v=v,f=f,uv=v[f][:,:,:2]).check(j,[2.3,2.3,2],np.eye(3)*.3**2)
    assert r[0]==0 and r[1]>4

def args():
    m=np.array([M,[.05,.3,2.],[.2,.2,2.]])
    return dict(sample_points=m,means=m,covariance=np.tile(C,(3,1,1)),normals=np.tile([0.,0.,-1.],(3,1)),point_region=np.array([1,1,0]),point_allowed=np.array([True,True,False]),vertices_camera=V,faces_camera=F,face_region=np.ones(2,int),face_allowed=np.ones(2,bool),K=K,canonical_vertices=V+np.array([1.,0.,0.]),canonical_faces=F,canonical_corner_uv=UV)

def test_integrated_schema_compact_and_protection():
    a=args();d,r=qualify(**a,multiface=True)
    assert r['schema']=='sharp2.canonical_binding/3';assert d['accepted'].tolist()==[True,False,False];assert d['patch_reason'].tolist()==[0,2,1]
    assert d['patch_faces'][0]==2;assert r['patch_reasons']['open_boundary']==1
    np.testing.assert_array_equal(d['canonical_means'][1:],a['means'][1:]);np.testing.assert_array_equal(d['canonical_covariance'][1:],a['covariance'][1:]);assert np.isnan(d['gradient'][1:]).all()
    compact,r=qualify(**a,multiface=True,compact=True);assert compact['source_row'].tolist()==[0];assert all(len(x)==1 for x in compact.values())

def test_legacy_unchanged():
    d,r=qualify(**args());assert r['schema']=='sharp2.canonical_binding/2';assert d['accepted'].tolist()==[True,True,False];assert 'patch_faces' not in d

def test_no_conflicting_modes():
    with pytest.raises(ValueError):qualify(**args(),multiface=True,strict_footprint=True)

@pytest.mark.parametrize('kw',[{'max_faces':0},{'gradient_tol':np.nan},{'plane_tol':-1},{'uv_error_tol':np.inf}])
def test_bad_options(kw):
    with pytest.raises(ValueError):oracle(**kw)

def test_bounded_curvature_rigid_pose():
    v=V.copy();v[3,2]+=.002
    # UV chart = projection onto the anchor plane, with native 3D geometry.
    R=np.array([[0,0,1.],[0,1,0.],[-1.,0,0]])
    assert oracle(v=v,p=v@R.T,curved=False).check(0,M,C)[0]==6
    r=oracle(v=v,p=v@R.T,curved=True).check(0,M,C)
    assert r[:2]==(0,2);assert max(r[2:])<1e-12

def test_curvature_budget_and_normal_change():
    v=V.copy();v[3,2]+=.02
    assert oracle(v=v,curved=True).check(0,M,C)[0]==6
    v[3,2]+=.2
    assert oracle(v=v,curved=True,plane_sigma_tol=100.).check(0,M,C)[0]==6

def test_chart_overlap_predicate():
    from multiface_support import _interior_overlap
    a=np.array([[0.,0.],[0,1],[1,0]]);b=np.array([[1.,0],[0,1],[1,1]])
    assert not _interior_overlap(a,b)
    assert _interior_overlap(a,a*.5+.1)
    assert not _interior_overlap(a,b+2.)

def test_curved_opt_in_report():
    d,r=qualify(**args(),multiface=True,multiface_curved=True)
    assert r['patch_policy']=='bounded_near_planar_chart';assert d['accepted'].tolist()==[True,False,False]
    with pytest.raises(ValueError):qualify(**args(),multiface_curved=True)

def test_affine_disagreement_bound_random_points():
    p=V.copy();p[3,0]+=.001
    o=oracle(p=p,warp_sigma_tol=1.)
    r=o.check(0,M,C);assert r[0]==0
    _,a=o._map(0);_,b=o._map(1)
    rng=np.random.default_rng(42);u=rng.normal(size=(1000,3));u/=np.linalg.norm(u,axis=1)[:,None]
    x=M+3.5*u@np.linalg.cholesky(C).T
    Fa,_,sa,pa,*_=a;Fb,_,sb,pb,*_=b
    err=np.linalg.norm((x-sa)@Fa.T+pa-((x-sb)@Fb.T+pb),axis=1)
    assert err.max()<=r[2]+1e-12
