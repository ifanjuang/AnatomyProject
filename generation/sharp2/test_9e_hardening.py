import numpy as np
import pytest
from canonical_transport import transport
from facial_registration import register
from qualify_canonical_binding import qualify
from facial_geometry_compare import compare

V=np.array([[0.,0.,2.],[0,1,2],[1,0,2]])
F=np.array([[0,1,2]])
K=np.array([[100.,0,50],[0,100,50],[0,0,1.]])
UV=np.array([[[0.,0.],[0,1],[1,0]]])

def t(center,b=(.9,.05,.05),sigma=.01,**kw):
    return transport(V[None],V[None],np.array([0]),np.array([b]),np.array([center]),
        np.eye(3)[None]*sigma**2,np.array([[0.,0.,-1.]]),np.array([True]),**kw)

def test_outside_center_rejected():
    r=t([-.05,.05,2]);assert not r['accepted'][0];assert r['reason'][0]==7

def test_center_not_anchor():
    r=t([.10,.06,2.01]);assert r['accepted'][0]
    np.testing.assert_allclose(r['center_barycentric'][0],[.84,.06,.10])

def test_support_measured_and_optional_rejection():
    r=t([.05,.05,2],sigma=.03);assert r['accepted'][0] and not r['footprint_inside'][0]
    r=t([.05,.05,2],sigma=.03,strict_footprint=True);assert not r['accepted'][0] and r['reason'][0]==8
    r=t([.05,.05,2],sigma=.01,strict_footprint=True);assert r['accepted'][0] and r['footprint_inside'][0]

@pytest.mark.parametrize('sigma',[0,-1,float('nan'),float('inf')])
def test_invalid_sigma(sigma):
    with pytest.raises(ValueError):t([.05,.05,2],footprint_sigma=sigma)

def test_depth_cap_far_camera():
    args=([[2.,3.,20.2]],np.array([1]),np.array([True]),V*10,F,np.array([1]),np.array([True]),K)
    assert register(*args)['accepted'][0]
    r=register(*args,absolute_depth_tol=.05);assert not r['accepted'][0] and r['reason'][0]==6
    assert r['absolute_depth_error'][0]==pytest.approx(.2)

@pytest.mark.parametrize('tol',[0,-1,np.nan,np.inf])
def test_invalid_depth_cap(tol):
    with pytest.raises(ValueError):register([[.2,.3,2]],np.array([1]),np.array([True]),V,F,np.array([1]),np.array([True]),K,absolute_depth_tol=tol)

def test_compact_and_uv_center_covariance():
    p=np.array([[.2,.3,2],[.2,.3,2],[.05,.05,2]])
    m=p.copy();m[0,0]+=.05;m[2,0]=-.05
    c=np.tile(np.diag([.01,.02,.03])[None],(3,1,1)); n=np.tile([0.,0.,-1.],(3,1))
    d,r=qualify(sample_points=p,means=m,covariance=c,normals=n,point_region=np.array([1,0,1]),point_allowed=np.array([True,False,True]),vertices_camera=V,faces_camera=F,face_region=np.array([1]),face_allowed=np.array([True]),K=K,canonical_vertices=V+np.array([3,1,-1]),canonical_faces=F,canonical_corner_uv=UV,compact=True)
    assert r['schema']=='sharp2.canonical_binding/2' and r['transported']==1 and r['output_layout']=='canonical_subset'
    assert d['source_row'].tolist()==[0];assert all(len(a)==1 for a in d.values())
    np.testing.assert_allclose(d['uv1'][0],[.25,.3]);np.testing.assert_allclose(d['uv1_ray_anchor'][0],[.2,.3]);np.testing.assert_allclose(d['uv1_covariance'][0],c[0,:2,:2])
    assert r['transport_reasons']['7']==1

def test_uv_covariance_invariant_under_affine_transport():
    A=np.array([[1.5,.4,0],[0,.8,0],[0,0,1.]])
    cov=np.array([[[.01,.002,0],[.002,.02,0],[0,0,.001]]]);m=np.array([[.2,.3,2.01]])
    r=transport(V[None],(V@A.T)[None],np.array([0]),np.array([[.5,.3,.2]]),m,cov,np.array([[0.,0.,-1.]]),np.array([True]))
    assert r['accepted'][0]
    G=r['barycentric_gradient'][0];Gt=G@np.linalg.inv(A)
    np.testing.assert_allclose(G@cov[0]@G.T,Gt@r['covariance'][0]@Gt.T,atol=1e-14)

def test_native_depth_error_and_coverage():
    r=compare([[20.,20.]],[[20.2,np.nan]],np.array([[1,1]]),np.ones((1,2),bool))['regions']['1']
    assert r['median_abs_depth_native']==pytest.approx(.2);assert r['reference_overlap_fraction']==.5
