import numpy as np
import pytest
from gaussian_resolution import analyze, couple_frequency

K=np.array([[100.,0.,49.5],[0.,100.,39.5],[0.,0.,1.]])


def fixture(count=1):
    return [np.tile(a,(count,1)) for a in
            ([0.,0.,2.],[.08,.04,.01],[1.,0.,0.,0.],[0.,0.,1.])]


def run(*a, **kw):
    return analyze(*a,kw.pop('K',K),raster_hw=kw.pop('raster_hw',(80,100)),**kw)


def test_diagonal_oracle_and_units():
    r=run(*fixture())
    np.testing.assert_allclose(r['projected_sigma_px'],[[2.,4.]])
    np.testing.assert_allclose(r['normal_sigma_units'],[.01])
    np.testing.assert_allclose(r['tangent_section_sigma_units'],[[.04,.08]])
    np.testing.assert_allclose(r['tangent_sampling_px_per_unit'],[[50.,50.]])
    np.testing.assert_allclose(r['ideal_nyquist_cycles_per_unit'],[[25.,25.]])
    assert r['center_inside_raster'].all() and r['sampling_resolved'].all()
    assert not r['metric_validated'] and not r['geometry_published'] and not r['F_ready']


def test_rotated_cross_section_not_marginal():
    p,s,q,n=fixture(); q[0]=[np.cos(np.pi/8),0,np.sin(np.pi/8),0]
    r=run(p,s,q,n)
    from topology_moments import covariances
    C=covariances(s,q)[0]; U=r['tangent_basis'][0]
    expected=np.linalg.inv(U.T@np.linalg.solve(C,U))
    np.testing.assert_allclose(r['tangent_section_cov_units2'][0],expected,atol=1e-14)
    assert np.trace(r['tangent_marginal_cov_units2'][0])>np.trace(expected)
    np.testing.assert_allclose(r['normal_sigma_units'],[np.sqrt(C[2,2])])


def test_scale_invariance_and_focal_scaling():
    p,s,q,n=fixture(); a=run(p,s,q,n)
    b=run(p*7,s*7,q,n)
    np.testing.assert_allclose(a['projected_covariance_px2'],b['projected_covariance_px2'])
    np.testing.assert_allclose(a['tangent_sampling_px_per_unit']/7,b['tangent_sampling_px_per_unit'])
    np.testing.assert_allclose(a['normal_sigma_units']*7,b['normal_sigma_units'])
    k=K.copy();k[:2,:2]*=2
    c=run(p,s,q,n,K=k)
    np.testing.assert_allclose(c['projected_sigma_px'],2*a['projected_sigma_px'])
    np.testing.assert_allclose(c['tangent_sampling_px_per_unit'],2*a['tangent_sampling_px_per_unit'])


def test_offaxis_with_skew_finite_difference():
    p,s,q,n=fixture();p[0]=[.3,-.4,2.]
    k=K.copy();k[0,1]=12
    a=run(p,s,q,n,K=k)
    def project(x):return (x@k.T)[:2]/x[2]
    h=1e-5
    J=np.stack([(project(p[0]+h*v)-project(p[0]-h*v))/(2*h) for v in np.eye(3)],axis=1)
    np.testing.assert_allclose(a['projected_covariance_px2'][0],J@np.diag(s[0]**2)@J.T,rtol=1e-8)


def test_grazing_and_unavailable_normals_are_distinct():
    p,s,q,n=fixture(2);n[0]=[1.,0.,0.];n[1]=np.nan
    a=run(p,s,q,n,normal_valid=np.array([True,False]))
    assert a['projection_resolved'].all()
    assert a['normal_available'].tolist()==[True,False]
    assert not a['sampling_resolved'].any()
    assert np.isnan(a['ideal_nyquist_cycles_per_unit']).all()
    assert a['incidence_cos'][0]==0 and np.isnan(a['incidence_cos'][1])


def test_near_camera_unresolved_not_zero():
    p,s,q,n=fixture(); p[0,2]=.02
    a=run(p,s,q,n)
    assert not a['projection_resolved'][0] and not a['sampling_resolved'][0]
    assert np.isnan(a['projected_sigma_px']).all()
    np.testing.assert_allclose(a['normal_sigma_units'],[.01])


def test_crop_coordinates_and_offscreen_not_visibility():
    from camera_contract import resize_crop
    p,s,q,n=fixture()
    a=run(p,s,q,n)
    k=resize_crop(K,1.,1.,crop_x=80,crop_y=0)
    b=run(p,s,q,n,K=k,raster_hw=(80,20))
    np.testing.assert_allclose(a['projected_sigma_px'],b['projected_sigma_px'])
    assert not b['center_inside_raster'][0] and b['projection_resolved'][0]


def test_batch_and_input_immutability():
    args=fixture(5);before=[x.copy() for x in args]
    a=run(*args,batch=1);b=run(*args,batch=3)
    for k in a:
        if isinstance(a[k],np.ndarray):np.testing.assert_allclose(a[k],b[k],equal_nan=True)
    for x,y in zip(args,before):np.testing.assert_array_equal(x,y)


@pytest.mark.parametrize('bad',['scale','quaternion','normal','depth','budget','mask','K','shape'])
def test_invalid_inputs(bad):
    p,s,q,n=fixture();kw={}
    if bad=='scale':s[0,0]=0
    if bad=='quaternion':q[0,0]=0
    if bad=='normal':n[0,2]=2
    if bad=='depth':p[0,2]=0
    if bad=='budget':kw['max_rows']=0
    if bad=='mask':kw['normal_valid']=[1]
    if bad=='K':kw['K']=np.eye(4)
    if bad=='shape':kw['raster_hw']=(0,100)
    with pytest.raises(ValueError):run(p,s,q,n,**kw)


def test_frequency_coupling_and_unknown():
    a=run(*fixture(2))
    t=np.array([[1.,0.,0.],[np.nan,np.nan,np.nan]])
    e=dict(schema='sharp2.frequency_evidence/1',rows=2,raster_hw=[80,100],
           tensor_order=['xx','xy','yy'],bands=[dict(radius_px=1,
           supported=np.array([True,False]),target_tensor=t,render_tensor=t*.5,residual_tensor=t*.25)])
    r=couple_frequency(a,e)
    np.testing.assert_allclose(r['target_footprint_energy'],[16.,np.nan])
    np.testing.assert_allclose(r['residual_footprint_energy'],[4.,np.nan])
    assert r['supported'].tolist()==[True,False] and not r['geometry_published']
    e['raster_hw']=[100,80]
    with pytest.raises(ValueError):couple_frequency(a,e)


def test_reject_indefinite_frequency_tensor():
    a=run(*fixture())
    t=np.array([[1.,2.,1.]])
    e=dict(schema='sharp2.frequency_evidence/1',rows=1,raster_hw=[80,100],
           tensor_order=['xx','xy','yy'],bands=[dict(radius_px=1,
           supported=np.array([True]),target_tensor=t,render_tensor=t,residual_tensor=t)])
    with pytest.raises(ValueError,match='PSD'):couple_frequency(a,e)
