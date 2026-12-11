import torch
from multisource_job import G
from deformation_audit import audit


def scene(depth):
    z=torch.tensor(depth,dtype=torch.float32);p=torch.stack((torch.arange(len(z))*z/100,torch.zeros_like(z),z),-1)[None]
    s=torch.full_like(p,.012);q=torch.zeros((1,len(z),4));q[...,0]=1
    return G(p,s,q,torch.zeros_like(p),torch.ones((1,len(z))))


def test_native_depth_jump_not_a_hole():
    g=scene([2.,3.]);v=torch.ones(2,dtype=torch.bool)
    r=audit(g,g,[1,1,2],100.,(100,100),visible=v)
    assert r['counts']['depth_jump_boundaries']==1
    assert r['counts']['plausible_edges']==0
    assert all(x['new_projected_gap_edges']==0 for x in r['views'].values())


def test_ray_preserving_move_reveals_oblique_gap():
    g=scene([2.,2.]);p=g.mean_vectors.clone();p[:,1]*=1.10
    h=g._replace(mean_vectors=p,singular_values=g.singular_values.clone());h.singular_values[:,1]*=1.10
    r=audit(g,h,[1,1,2],100.,(100,100),visible=torch.ones(2,dtype=torch.bool))
    assert r['counts']['plausible_edges']==1 and r['counts']['new_3d_gap_edges']==1
    assert r['views']['0.0']['new_projected_gap_edges']==0
    assert any(r['views'][a]['new_projected_gap_edges'] for a in ('-15.0','15.0'))


def test_layer_and_unobserved_edges_not_joined():
    g=scene([2.,2.]);v=torch.ones(2,dtype=torch.bool)
    assert audit(g,g,[2,1,1],100.,(100,100),visible=v)['counts']['grid_edges']==0
    v[1]=False
    assert audit(g,g,[1,1,2],100.,(100,100),visible=v)['counts']['unobserved_edges']==1


def test_small_fractional_jump_over_one_pixel_remains_ambiguous():
    g=scene([2.,2.03]);v=torch.ones(2,dtype=torch.bool)
    r=audit(g,g,[1,1,2],100.,(100,100),visible=v)
    assert r['counts']['depth_jump_boundaries']==0
    assert r['counts']['ambiguous_steep_edges']==1
    assert r['counts']['plausible_edges']==0


def test_explicit_graph_keeps_occlusions_and_new_gaps_distinct():
    g=scene([2.,2.,3.]);p=g.mean_vectors.clone();p[:,1]*=1.1
    h=g._replace(mean_vectors=p);maps={}
    r=audit(g,h,[1,1,3],100.,(100,100),visible=torch.ones(3,dtype=torch.bool),edge_maps=maps,chunk=1)
    assert maps['edge_class'][:,0].tolist()==[5,2,0]
    assert maps['edge_class'][:,1].tolist()==[0,0,0]
    assert maps['new_3d_gap'][:,0].tolist()==[True,False,False]
    assert maps['new_projected_gap'][0,0,1:].any()
    assert not maps['comparable_projected'][1].any()


def test_unobserved_grid_is_explicitly_unknown():
    g=scene([2.,2.]);m={}
    r=audit(g,g,[1,1,2],100.,(100,100),visible=torch.zeros(2,dtype=torch.bool),edge_maps=m)
    assert r['counts']['grid_edges']==r['counts']['unobserved_edges']==1
    assert m['edge_class'][:,0].tolist()==[1,0]
