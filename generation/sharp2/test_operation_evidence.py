import torch
from operation_evidence import operation_evidence


def test_unknown_and_protected():
    e=dict(surface_input_valid=torch.tensor([True,True,True]),footprint_bound_valid=torch.tensor([True,True,False]),support_crosses_camera=torch.zeros(3,dtype=torch.bool),footprint_missing_bound=torch.zeros(3),footprint_max_log_jump_bound=torch.tensor([0.,.2,0.]),depth_normal_dispersion=torch.tensor([.1,.2,float('nan')]),external_normal_dispersion=torch.full((3,),float('nan')),neighborhood_complete=torch.tensor([False,True,False]),neighborhood_tangent_compatible_count=torch.tensor([-1,1,-1]),neighborhood_parallel_separated_count=torch.tensor([-1,0,-1]),surface_center_log_error=torch.full((3,),.04))
    r=operation_evidence(e,torch.ones(3),torch.ones(3))
    assert r['operation_geometry_protected'].tolist()==[False,True,True]
    assert not r['operation_structure_candidate'].any()
    assert not r['operation_merge_review'].any()
    assert torch.isfinite(r['operation_complexity_priority'][:2]).all()
    assert torch.isnan(r['operation_complexity_priority'][2])
